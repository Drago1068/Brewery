import re
import uuid
from typing import Annotated

from fastapi import Cookie, Depends, Header, Request
from sqlalchemy.orm import Session

from brewing_api.application.auth import SignedIn, authenticate
from brewing_api.application.errors import ConflictError, ForbiddenError
from brewing_api.application.phase3.csrf import SAFE_METHODS
from brewing_api.domain.identity.models import User
from brewing_api.platform.config import Settings, get_settings
from brewing_api.platform.database import get_db

Db = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


# The only saves a reviewer may make: their own sign-in and studies, comments, skill sign-offs
# (which check that the Admin allowed it), and calculations that store nothing. Any route not
# listed is refused, so a new one is safe.
REVIEWER_SAVES = {
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/me/sign-in"),
    ("POST", "/api/v1/auth/brewery"),
    ("POST", "/api/v1/comments"),
    ("DELETE", "/api/v1/comments/{comment_id}"),
    ("POST", "/api/v1/education/placement"),
    ("POST", "/api/v1/academy/tests/{kind}/{subject}"),
    ("DELETE", "/api/v1/academy/progress"),
    ("POST", "/api/v1/academy/sign-offs"),
    ("DELETE", "/api/v1/academy/sign-offs/{sign_off_id}"),
    ("POST", "/api/v1/recipe-calculations/preview"),
    ("POST", "/api/v1/recipe-calculations/adjust"),
}


def _reviewer_may_save(request: Request) -> bool:
    for method, template in REVIEWER_SAVES:
        pattern = "/".join(
            "[^/]+" if part.startswith("{") else re.escape(part) for part in template.split("/")
        )
        if request.method == method and re.fullmatch(pattern, request.url.path):
            return True
    return False


def current_sign_in(
    request: Request,
    db: Db,
    settings: AppSettings,
    brewing_session: Annotated[str | None, Cookie()] = None,
) -> SignedIn:
    signed_in = authenticate(db, settings, brewing_session)
    if (
        signed_in.account.is_reviewer
        and request.method not in SAFE_METHODS
        and not _reviewer_may_save(request)
    ):
        raise ForbiddenError(
            "Your sign-in is for reviewing: you can look around and comment, "
            "but not change anything",
            code="REVIEW_ONLY",
        )
    return signed_in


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
