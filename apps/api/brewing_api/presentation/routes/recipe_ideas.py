import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from brewing_api.application import recipe_ideas as service
from brewing_api.application.errors import DomainError
from brewing_api.platform.config import get_settings
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["ai recipe ideas"])


class IdeasRequest(BaseModel):
    """wish: what the brewer feels like, in their words; max_buy: how many different
    ingredients they will buy (null: no limit); equipment_profile_id: the brewhouse and
    batch size new recipes are for (null: the default profile)."""

    wish: str | None = Field(default=None, max_length=300)
    max_buy: int | None = Field(default=None, ge=0, le=20)
    equipment_profile_id: uuid.UUID | None = None


def get_idea_maker() -> service.IdeaMaker:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise DomainError(
            "AI recipe ideas are off. Set ANTHROPIC_API_KEY on the server to turn them on.",
            503,
            code="AI_REVIEW_OFF",
        )
    return service.AnthropicIdeaMaker(settings.anthropic_api_key, settings.ai_review_model)


IdeaMaker = Annotated[service.IdeaMaker, Depends(get_idea_maker)]


@router.post("/recipe-ideas", status_code=201)
def create_ideas(command: IdeasRequest, db: Db, user: CurrentUser, maker: IdeaMaker) -> dict:
    """Ask the AI what to brew from the inventory. No recipe is created until an idea is
    opened in the editor and saved."""
    return service.request_ideas(
        db, user, command.wish, command.max_buy, command.equipment_profile_id, maker
    )


@router.get("/recipe-ideas")
def list_ideas(db: Db, user: CurrentUser) -> dict:
    """The latest ideas, newest first, and whether the AI is switched on."""
    enabled = bool(get_settings().anthropic_api_key)
    return {"enabled": enabled, "runs": service.list_ideas(db, user)}


@router.get("/recipe-ideas/{ideas_id}/new/{number}")
def get_idea(ideas_id: uuid.UUID, number: int, db: Db, user: CurrentUser) -> dict:
    return service.get_idea(db, user, ideas_id, number)
