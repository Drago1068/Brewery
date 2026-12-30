import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from pwdlib import PasswordHash
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from brewing_api.application.errors import DomainError, NotFoundError
from brewing_api.application.phase3.tokens import csrf_digest, generate_csrf_token
from brewing_api.domain.identity.models import Account, AuthSession, BreweryMember, User
from brewing_api.platform.config import Settings
from brewing_api.platform.time import utc_now

password_hash = PasswordHash.recommended()
# Checked when the name is unknown, so the answer takes as long as for a real one.
_NOBODY = password_hash.hash(secrets.token_urlsafe(16))

MAX_WRONG_PASSWORDS = 10
WRONG_PASSWORD_WINDOW = timedelta(minutes=10)
_wrong_passwords: dict[str, list[datetime]] = {}


def reset_wrong_passwords() -> None:
    _wrong_passwords.clear()


def _recent_wrong_passwords(key: str) -> list[datetime]:
    cutoff = utc_now() - WRONG_PASSWORD_WINDOW
    if len(_wrong_passwords) > 1000:  # Made-up names must not fill the memory.
        for name in [k for k, stamps in _wrong_passwords.items() if stamps[-1] <= cutoff]:
            del _wrong_passwords[name]
    return [stamp for stamp in _wrong_passwords.get(key, []) if stamp > cutoff]


@dataclass(frozen=True)
class SignedIn:
    account: Account
    brewery: User
    session: AuthSession


def token_digest(token: str, secret: str) -> str:
    return hashlib.sha256(f"{secret}:{token}".encode()).hexdigest()


def ensure_bootstrap_user(db: Session, settings: Settings) -> User:
    """Create the first sign-in and its brewery, once.

    Later starts leave both alone: the sign-in name and password may have been changed in the app,
    and the ones in .env must not come back as a second way in.
    """
    brewery = db.scalar(
        select(User)
        .join(BreweryMember, BreweryMember.brewery_id == User.id)
        .join(Account, Account.id == BreweryMember.account_id)
        .order_by(Account.is_admin.desc(), Account.created_at, BreweryMember.created_at)
        .limit(1)
    )
    if brewery is None:
        hashed = password_hash.hash(settings.bootstrap_admin_password)
        brewery = User(username=settings.bootstrap_admin_username, password_hash=hashed)
        account = Account(
            username=settings.bootstrap_admin_username, password_hash=hashed, is_admin=True
        )
        db.add_all([brewery, account])
        db.flush()
        db.add(BreweryMember(account_id=account.id, brewery_id=brewery.id))
        db.commit()
    return brewery


def find_account(db: Session, username: str) -> Account | None:
    return db.scalar(
        select(Account).where(func.lower(Account.username) == func.lower(username.strip()))
    )


def member_breweries(db: Session, account_id: uuid.UUID) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .join(BreweryMember, BreweryMember.brewery_id == User.id)
            .where(BreweryMember.account_id == account_id, User.is_active.is_(True))
            .order_by(User.created_at, User.id)
        )
    )


def login(
    db: Session, settings: Settings, username: str, password: str, origin: str = ""
) -> tuple[SignedIn, str, str]:
    # Counted per address of the app, so guessing from outside doesn't lock the home network out.
    key = f"{origin} {username.strip().lower()}"
    wrong = _recent_wrong_passwords(key)
    if len(wrong) >= MAX_WRONG_PASSWORDS:
        wait = int((wrong[0] + WRONG_PASSWORD_WINDOW - utc_now()).total_seconds()) + 1
        raise DomainError(
            "Too many wrong passwords. Wait 10 minutes, then try again.",
            429,
            code="TOO_MANY_SIGN_INS",
            extra={"retry_after": wait},
        )
    account = find_account(db, username)
    right = password_hash.verify(password, account.password_hash if account else _NOBODY)
    if account is None or not account.is_active or not right:
        _wrong_passwords[key] = [*wrong, utc_now()]
        raise DomainError("Invalid username or password", 401)
    _wrong_passwords.pop(key, None)
    breweries = member_breweries(db, account.id)
    if not breweries:
        raise DomainError("This sign-in has no brewery yet", 403)
    brewery = next((b for b in breweries if b.id == account.last_brewery_id), breweries[0])
    token = secrets.token_urlsafe(48)
    csrf = generate_csrf_token()
    session = AuthSession(
        account_id=account.id,
        user_id=brewery.id,
        token_hash=token_digest(token, settings.session_secret),
        csrf_token_hash=csrf_digest(csrf, settings.session_secret),
        expires_at=utc_now() + timedelta(hours=settings.session_ttl_hours),
    )
    db.add(session)
    db.info["account_id"] = account.id
    db.commit()
    return SignedIn(account, brewery, session), token, csrf


def authenticate(db: Session, settings: Settings, token: str | None) -> SignedIn:
    if not token:
        raise DomainError("Authentication required", 401)
    session = db.scalar(
        select(AuthSession).where(
            AuthSession.token_hash == token_digest(token, settings.session_secret),
            AuthSession.expires_at > utc_now(),
        )
    )
    if session is None:
        raise DomainError("Session is invalid or expired", 401)
    account = db.get(Account, session.account_id)
    brewery = db.get(User, session.user_id)
    if account is None or not account.is_active or brewery is None or not brewery.is_active:
        raise DomainError("User is inactive", 403)
    member = db.scalar(
        select(BreweryMember.id).where(
            BreweryMember.account_id == account.id, BreweryMember.brewery_id == brewery.id
        )
    )
    if member is None:
        raise DomainError("Session is invalid or expired", 401)
    # Read by audit(), so the log names the person as well as the brewery.
    db.info["account_id"] = account.id
    return SignedIn(account, brewery, session)


def open_brewery(db: Session, signed_in: SignedIn, brewery_id: uuid.UUID) -> SignedIn:
    brewery = next(
        (b for b in member_breweries(db, signed_in.account.id) if b.id == brewery_id), None
    )
    if brewery is None:
        raise NotFoundError("Brewery not found")
    signed_in.session.user_id = brewery.id
    signed_in.account.last_brewery_id = brewery.id
    return SignedIn(signed_in.account, brewery, signed_in.session)


def logout(db: Session, settings: Settings, token: str | None) -> None:
    if token:
        session = db.scalar(
            select(AuthSession).where(
                AuthSession.token_hash == token_digest(token, settings.session_secret)
            )
        )
        if session:
            db.delete(session)
            db.commit()
