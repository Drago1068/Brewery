from hashlib import sha256
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Request, Response

from brewing_api.application import accounts
from brewing_api.application import auth as auth_service
from brewing_api.application.errors import DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.application.phase3.tokens import csrf_digest, generate_csrf_token
from brewing_api.presentation.dependencies import AppSettings, CurrentSignIn, CurrentUser, Db
from brewing_api.presentation.schemas import (
    LoginRequest,
    MeResponse,
    OpenBrewery,
    ProfileUpdate,
    SignInUpdate,
)

PNG = b"\x89PNG\r\n\x1a\n"
MAX_LOGO_BYTES = 500_000

router = APIRouter(prefix="/auth", tags=["identity"])


@router.post("/login")
def login(
    command: LoginRequest, request: Request, response: Response, db: Db, settings: AppSettings
) -> dict:
    # Already checked against the app's own addresses by Phase3SecurityMiddleware.
    origin = request.headers.get("origin") or ""
    signed_in, token, csrf = auth_service.login(
        db, settings, command.username, command.password, origin
    )
    response.set_cookie(
        "brewing_session",
        token,
        httponly=True,
        # The web address is https; the home network address is not and would lose the cookie.
        secure=settings.session_cookie_secure or origin.startswith("https://"),
        samesite="lax",
        max_age=settings.session_ttl_hours * 3600,
        path="/",
    )
    account, brewery = signed_in.account, signed_in.brewery
    audit(db, brewery.id, "USER_LOGGED_IN", "Account", account.id)
    db.commit()
    return {
        "id": str(account.id),
        "username": account.username,
        "brewery_id": str(brewery.id),
        "csrf_token": csrf,
    }


@router.get("/csrf")
def csrf(signed_in: CurrentSignIn, db: Db, settings: AppSettings) -> dict:
    token = generate_csrf_token()
    signed_in.session.csrf_token_hash = csrf_digest(token, settings.session_secret)
    db.commit()
    return {"csrf_token": token}


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    db: Db,
    settings: AppSettings,
    signed_in: CurrentSignIn,
    brewing_session: Annotated[str | None, Cookie()] = None,
) -> None:
    auth_service.logout(db, settings, brewing_session)
    response.delete_cookie("brewing_session", path="/")
    audit(db, signed_in.brewery.id, "USER_LOGGED_OUT", "Account", signed_in.account.id)
    db.commit()


@router.get("/me", response_model=MeResponse)
def me(signed_in: CurrentSignIn, db: Db) -> dict:
    return accounts.me(db, signed_in)


@router.patch("/me", response_model=MeResponse)
def update_me(command: ProfileUpdate, signed_in: CurrentSignIn, user: CurrentUser, db: Db) -> dict:
    if "brewery_name" in command.model_fields_set:
        accounts.require_admin(signed_in)
        user.brewery_name = command.brewery_name or None
    if "display_name" in command.model_fields_set:
        signed_in.account.display_name = command.display_name or None
    audit(db, user.id, "PROFILE_UPDATED", "Account", signed_in.account.id)
    db.commit()
    return accounts.me(db, signed_in)


@router.post("/me/sign-in", response_model=MeResponse)
def change_sign_in(command: SignInUpdate, signed_in: CurrentSignIn, db: Db) -> dict:
    accounts.change_sign_in(db, signed_in, command)
    return accounts.me(db, signed_in)


@router.post("/brewery", response_model=MeResponse)
def open_brewery(command: OpenBrewery, signed_in: CurrentSignIn, db: Db) -> dict:
    opened = auth_service.open_brewery(db, signed_in, command.brewery_id)
    db.commit()
    return accounts.me(db, opened)


@router.get("/me/logo")
def logo(user: CurrentUser) -> Response:
    if user.brewery_logo is None:
        raise NotFoundError("No brewery logo")
    # The app asks for it with ?v=<version>, so a cached copy never goes stale.
    headers = {
        "Cache-Control": "private, max-age=31536000, immutable",
        "X-Content-Type-Options": "nosniff",
    }
    return Response(user.brewery_logo, media_type="image/png", headers=headers)


async def _png_body(request: Request) -> bytes:
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_LOGO_BYTES:
            raise DomainError("The logo is too large (500 KB at most)", 413)
    if not data.startswith(PNG):
        raise DomainError("The logo must be a PNG image", 422)
    return bytes(data)


@router.put("/me/logo", response_model=MeResponse)
def save_logo(
    data: Annotated[bytes, Depends(_png_body)],
    signed_in: CurrentSignIn,
    user: CurrentUser,
    db: Db,
) -> dict:
    accounts.require_admin(signed_in)
    user.brewery_logo = data
    user.brewery_logo_version = sha256(data).hexdigest()[:16]
    audit(db, user.id, "BREWERY_LOGO_SAVED", "User", user.id)
    db.commit()
    return accounts.me(db, signed_in)


@router.delete("/me/logo", response_model=MeResponse)
def remove_logo(signed_in: CurrentSignIn, user: CurrentUser, db: Db) -> dict:
    accounts.require_admin(signed_in)
    user.brewery_logo = None
    user.brewery_logo_version = None
    audit(db, user.id, "BREWERY_LOGO_REMOVED", "User", user.id)
    db.commit()
    return accounts.me(db, signed_in)
