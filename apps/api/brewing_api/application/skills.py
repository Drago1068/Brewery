"""Practical skills, and who has shown them.

A test proves what someone knows. A sign-off says that a named person watched them do it. The
Admin can sign off, and so can anyone the Admin allows; nobody can sign off their own skills.
"""

import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from brewing_api.application.accounts import may_sign_off
from brewing_api.application.auth import SignedIn
from brewing_api.application.errors import (
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
)
from brewing_api.application.events import audit
from brewing_api.domain.education.curriculum import built_in
from brewing_api.domain.education.models import SkillSignOff
from brewing_api.domain.identity.models import Account, BreweryMember
from brewing_api.platform.time import utc_now


def _name(account: Account) -> str:
    return account.display_name or account.username


def _skill_ids() -> set[str]:
    return {skill.id for module in built_in() for skill in module.skills}


def _people(db: Session, brewery_id: uuid.UUID) -> list[Account]:
    return list(
        db.scalars(
            select(Account)
            .join(BreweryMember, BreweryMember.account_id == Account.id)
            .where(BreweryMember.brewery_id == brewery_id, Account.is_active.is_(True))
            .order_by(Account.created_at, Account.id)
        )
    )


def signed_off(
    db: Session, brewery_id: uuid.UUID, account_id: uuid.UUID
) -> dict[str, SkillSignOff]:
    """Skill id to the sign-off that stands, for one person in one brewery."""
    rows = db.scalars(
        select(SkillSignOff).where(
            SkillSignOff.owner_id == brewery_id,
            SkillSignOff.account_id == account_id,
            SkillSignOff.withdrawn_at.is_(None),
        )
    )
    known = _skill_ids()
    return {row.skill_id: row for row in rows if row.skill_id in known}


def _require_signer(signed_in: SignedIn) -> None:
    if not may_sign_off(signed_in.account):
        raise ForbiddenError("Only the Admin, or someone the Admin chose, can sign off skills")


def _person(people: list[Account], account_id: uuid.UUID) -> Account:
    found = next((p for p in people if p.id == account_id), None)
    if found is None:
        raise NotFoundError("Person not found")
    return found


def listing(db: Session, signed_in: SignedIn, person_id: uuid.UUID | None) -> dict:
    """Every skill and whether this person has shown it: yourself, or anyone if you sign off."""
    me = signed_in.account
    if person_id not in (None, me.id):
        _require_signer(signed_in)
    people = _people(db, signed_in.brewery.id)
    signs = may_sign_off(me)
    person = me if person_id is None else _person(people, person_id)
    signed = signed_off(db, signed_in.brewery.id, person.id)

    def view(row: SkillSignOff | None) -> dict | None:
        if row is None:
            return None
        return {
            "id": row.id,
            "shown_on": row.shown_on,
            "signed_by": row.signed_by,
            "note": row.note,
            "can_withdraw": signs and (me.is_admin or row.signer_id == me.id),
        }

    return {
        "person": {"id": person.id, "name": _name(person)},
        "is_me": person.id == me.id,
        "can_sign": signs and person.id != me.id,
        # Whom this person can ask, since nobody signs off their own.
        "signers": [_name(p) for p in people if may_sign_off(p) and p.id != person.id],
        "people": [{"id": p.id, "name": _name(p)} for p in people] if signs else [],
        "modules": [
            {
                "id": m.id,
                "title": m.title,
                "audience": m.audience,
                "skills": [
                    {
                        "id": skill.id,
                        "title": skill.title,
                        "look_for": list(skill.look_for),
                        "sign_off": view(signed.get(skill.id)),
                    }
                    for skill in m.skills
                ],
            }
            for m in built_in()
            if m.skills
        ],
    }


def sign_off(db: Session, signed_in: SignedIn, command) -> dict:
    _require_signer(signed_in)
    if command.account_id == signed_in.account.id:
        raise ForbiddenError("Someone else has to sign off your own skills")
    person = _person(_people(db, signed_in.brewery.id), command.account_id)
    if command.skill_id not in _skill_ids():
        raise NotFoundError("Skill not found")
    # A day of slack: the brewery's calendar can be ahead of UTC.
    if command.shown_on > utc_now().date() + timedelta(days=1):
        raise DomainError("The date is in the future", 422)
    row = SkillSignOff(
        owner_id=signed_in.brewery.id,
        account_id=person.id,
        skill_id=command.skill_id,
        shown_on=command.shown_on,
        note=command.note or None,
        signer_id=signed_in.account.id,
        signed_by=_name(signed_in.account),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError as error:
        db.rollback()
        raise ConflictError("This skill is already signed off") from error
    audit(
        db,
        signed_in.brewery.id,
        "SKILL_SIGNED_OFF",
        "SkillSignOff",
        row.id,
        {"skill": row.skill_id, "person": str(person.id)},
    )
    db.commit()
    return listing(db, signed_in, person.id)


def withdraw(db: Session, signed_in: SignedIn, sign_off_id: uuid.UUID) -> None:
    """Take a sign-off back. The row stays, with who withdrew it and when."""
    row = db.get(SkillSignOff, sign_off_id)
    if row is None or row.owner_id != signed_in.brewery.id or row.withdrawn_at is not None:
        raise NotFoundError("Sign-off not found")
    _require_signer(signed_in)
    if not signed_in.account.is_admin and row.signer_id != signed_in.account.id:
        raise ForbiddenError("Only the Admin or the person who signed it can withdraw it")
    row.withdrawn_at = utc_now()
    row.withdrawn_by = _name(signed_in.account)
    audit(
        db,
        signed_in.brewery.id,
        "SKILL_SIGN_OFF_WITHDRAWN",
        "SkillSignOff",
        row.id,
        {"skill": row.skill_id, "person": str(row.account_id)},
    )
    db.commit()
