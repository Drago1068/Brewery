"""People who sign in, and which breweries each of them can open."""

import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from brewing_api.application.auth import SignedIn, find_account, member_breweries, password_hash
from brewing_api.application.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
)
from brewing_api.application.events import audit
from brewing_api.domain.identity.models import Account, AuthSession, BreweryMember, User

# Not a hash, so no password can ever match it.
NO_PASSWORD = "!"


def _commit_username(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("That sign-in name is already taken") from error


def _check_username_free(db: Session, username: str, account_id: uuid.UUID | None = None) -> None:
    taken = find_account(db, username)
    if taken is not None and taken.id != account_id:
        raise ConflictError("That sign-in name is already taken")


def _end_sessions(db: Session, account_id: uuid.UUID, *conditions) -> None:
    db.execute(delete(AuthSession).where(AuthSession.account_id == account_id, *conditions))


def may_sign_off(account: Account) -> bool:
    return account.is_admin or account.can_sign_off


def me(db: Session, signed_in: SignedIn) -> dict:
    account, brewery = signed_in.account, signed_in.brewery
    return {
        "id": account.id,
        "username": account.username,
        "display_name": account.display_name,
        "is_admin": account.is_admin,
        "is_reviewer": account.is_reviewer,
        "can_sign_off": may_sign_off(account),
        "brewery_id": brewery.id,
        "brewery_name": brewery.brewery_name,
        "brewery_logo_version": brewery.brewery_logo_version,
        "breweries": [
            {"id": b.id, "name": b.brewery_name} for b in member_breweries(db, account.id)
        ],
    }


def change_sign_in(db: Session, signed_in: SignedIn, command) -> None:
    account = signed_in.account
    if not password_hash.verify(command.current_password, account.password_hash):
        raise DomainError("The current password is not right", 422)
    if command.username:
        _check_username_free(db, command.username, account.id)
        account.username = command.username
    if command.new_password:
        account.password_hash = password_hash.hash(command.new_password)
        # Signs out every other device; this one stays in.
        _end_sessions(db, account.id, AuthSession.id != signed_in.session.id)
    audit(
        db,
        signed_in.brewery.id,
        "SIGN_IN_CHANGED",
        "Account",
        account.id,
        {"username": bool(command.username), "password": bool(command.new_password)},
    )
    _commit_username(db)


def require_admin(signed_in: SignedIn) -> None:
    if not signed_in.account.is_admin:
        raise ForbiddenError("Only the Admin can change breweries and people")


def access(db: Session) -> dict:
    members: dict[uuid.UUID, list[uuid.UUID]] = {}
    for account_id, brewery_id in db.execute(
        select(BreweryMember.account_id, BreweryMember.brewery_id)
    ):
        members.setdefault(account_id, []).append(brewery_id)
    return {
        "breweries": [
            {"id": b.id, "name": b.brewery_name}
            for b in db.scalars(select(User).order_by(User.created_at, User.id))
        ],
        "accounts": [
            {
                "id": a.id,
                "username": a.username,
                "display_name": a.display_name,
                "is_admin": a.is_admin,
                "is_reviewer": a.is_reviewer,
                "can_sign_off": may_sign_off(a),
                "is_active": a.is_active,
                "brewery_ids": members.get(a.id, []),
            }
            for a in db.scalars(select(Account).order_by(Account.created_at, Account.id))
        ],
    }


def create_brewery(db: Session, signed_in: SignedIn, command) -> dict:
    if db.scalar(
        select(User.id).where(func.lower(User.brewery_name) == func.lower(command.name)).limit(1)
    ):
        raise ConflictError("There is already a brewery with that name")
    brewery = User(
        username=f"brewery-{uuid.uuid4().hex[:12]}",
        password_hash=NO_PASSWORD,
        brewery_name=command.name,
    )
    db.add(brewery)
    db.flush()
    if command.include_me:
        db.add(BreweryMember(account_id=signed_in.account.id, brewery_id=brewery.id))
    audit(db, signed_in.brewery.id, "BREWERY_CREATED", "User", brewery.id)
    db.commit()
    return access(db)


def _check_breweries(db: Session, brewery_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    wanted = set(brewery_ids)
    if len(set(db.scalars(select(User.id).where(User.id.in_(wanted))))) != len(wanted):
        raise NotFoundError("Brewery not found")
    return wanted


def create_account(db: Session, signed_in: SignedIn, command) -> dict:
    wanted = _check_breweries(db, command.brewery_ids)
    _check_username_free(db, command.username)
    account = Account(
        username=command.username,
        display_name=command.display_name or None,
        password_hash=password_hash.hash(command.password),
        is_reviewer=command.is_reviewer,
        can_sign_off=command.can_sign_off,
    )
    db.add(account)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("That sign-in name is already taken") from error
    db.add_all(BreweryMember(account_id=account.id, brewery_id=b) for b in wanted)
    audit(db, signed_in.brewery.id, "ACCOUNT_CREATED", "Account", account.id)
    db.commit()
    return access(db)


def update_account(db: Session, signed_in: SignedIn, account_id: uuid.UUID, command) -> dict:
    account = db.get(Account, account_id)
    if account is None:
        raise NotFoundError("Sign-in not found")
    if account.id == signed_in.account.id:
        if command.is_active is False or command.new_password:
            raise DomainError("Change your own sign-in under Profile", 422)
        if command.brewery_ids is not None and signed_in.brewery.id not in command.brewery_ids:
            raise DomainError("Open another brewery before leaving this one", 422)
    if command.is_reviewer is not None:
        if command.is_reviewer and account.is_admin:
            raise DomainError("The Admin can't be a reviewer", 422)
        account.is_reviewer = command.is_reviewer
    if command.can_sign_off is not None:
        account.can_sign_off = command.can_sign_off
    if command.brewery_ids is not None:
        wanted = _check_breweries(db, command.brewery_ids)
        current = set(
            db.scalars(
                select(BreweryMember.brewery_id).where(BreweryMember.account_id == account.id)
            )
        )
        removed = current - wanted
        db.execute(
            delete(BreweryMember).where(
                BreweryMember.account_id == account.id, BreweryMember.brewery_id.in_(removed)
            )
        )
        _end_sessions(db, account.id, AuthSession.user_id.in_(removed))
        db.add_all(BreweryMember(account_id=account.id, brewery_id=b) for b in wanted - current)
    if command.new_password:
        account.password_hash = password_hash.hash(command.new_password)
        _end_sessions(db, account.id)
    if command.is_active is not None:
        account.is_active = command.is_active
        if not command.is_active:
            _end_sessions(db, account.id)
    audit(
        db,
        signed_in.brewery.id,
        "ACCOUNT_UPDATED",
        "Account",
        account.id,
        {"fields": sorted(command.model_fields_set)},
    )
    db.commit()
    return access(db)
