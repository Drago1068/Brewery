import uuid
from typing import Annotated

from fastapi import Cookie, Depends, Header
from sqlalchemy.orm import Session

from brewing_api.application.auth import SignedIn, authenticate
from brewing_api.application.errors import ConflictError
from brewing_api.domain.identity.models import User
from brewing_api.platform.config import Settings, get_settings
from brewing_api.platform.database import get_db

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def current_sign_in(
    db: Db,
    settings: AppSettings,
    brewing_session: Annotated[str | None, Cookie()] = None,
) -> SignedIn:
    return authenticate(db, settings, brewing_session)


CurrentSignIn = Annotated[SignedIn, Depends(current_sign_in)]


def current_user(
    signed_in: CurrentSignIn,
    x_brewery_id: Annotated[uuid.UUID | None, Header()] = None,
) -> User:
    """The open brewery, which owns everything the request reads or writes.

    The app says which brewery its page was showing. If another tab has opened a different one
    since, the request stops here instead of saving into the wrong brewery.
    """
    if x_brewery_id is not None and x_brewery_id != signed_in.brewery.id:
        raise ConflictError("Another brewery was opened in this browser", code="BREWERY_CHANGED")
    return signed_in.brewery


CurrentUser = Annotated[User, Depends(current_user)]


def current_person(signed_in: CurrentSignIn, _brewery: CurrentUser) -> SignedIn:
    """The person and the brewery they have open, for what belongs to a person: study progress."""
    return signed_in


CurrentPerson = Annotated[SignedIn, Depends(current_person)]
