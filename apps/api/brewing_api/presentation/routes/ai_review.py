import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from brewing_api.application import ai_review as service
from brewing_api.application.errors import DomainError
from brewing_api.platform.config import get_settings
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["ai review"])


class AiReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    recipe_version_id: uuid.UUID
    created_at: datetime
    model: str
    review: service.RecipeReview


def get_reviewer() -> service.Reviewer:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise DomainError(
            "AI review is off. Set ANTHROPIC_API_KEY on the server to turn it on.",
            503,
            code="AI_REVIEW_OFF",
        )
    return service.AnthropicReviewer(settings.anthropic_api_key, settings.ai_review_model)


Reviewer = Annotated[service.Reviewer, Depends(get_reviewer)]


@router.post(
    "/recipe-versions/{version_id}/ai-reviews", response_model=AiReviewResponse, status_code=201
)
def create_review(version_id: uuid.UUID, db: Db, user: CurrentUser, reviewer: Reviewer):
    """Ask the AI to review this version. Advice only: the recipe is not changed."""
    return service.request_review(db, user, version_id, reviewer)


@router.get("/recipe-versions/{version_id}/ai-reviews", response_model=list[AiReviewResponse])
def list_reviews(version_id: uuid.UUID, db: Db, user: CurrentUser):
    return service.list_reviews(db, user, version_id)
