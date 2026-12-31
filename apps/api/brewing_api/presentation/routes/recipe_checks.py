import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from brewing_api.application.recipe_checks import run_checks
from brewing_api.application.style_library import style_names
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["recipe checks"])


@router.get("/recipe-versions/{version_id}/checks")
def recipe_checks(
    version_id: uuid.UUID,
    db: Db,
    user: CurrentUser,
    style: Annotated[str | None, Query(max_length=160)] = None,
) -> dict:
    """Style-range and process checks for one recipe version, or the same recipe against
    another ``style``."""
    return run_checks(db, user, version_id, style)


@router.get("/styles")
def styles(user: CurrentUser) -> list[dict]:
    """BJCP 2021 style names for the recipe style picker (built in, no import needed)."""
    del user
    return style_names()
