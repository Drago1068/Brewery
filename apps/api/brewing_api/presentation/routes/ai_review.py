import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from brewing_api.application import ai_review as service
from brewing_api.application.ai_client import get_ai_client
from brewing_api.platform.config import get_settings
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["ai review"])


class ReviewRequest(BaseModel):
    # Judge the recipe as this style instead of its own; the recipe is not changed.
    what_if_style: str | None = Field(default=None, max_length=160)


class ReviewQuestion(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=1000)


class ReviewMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    model: str
    question: str
    answer: service.ReviewAnswer


class StoredReview(service.RecipeReview):
    # Only on "what if" reviews.
    style_change: list[str] = []


class AiReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    recipe_version_id: uuid.UUID
    created_at: datetime
    model: str
    review: StoredReview
    what_if_style: str | None
    messages: list[ReviewMessageResponse]


def get_reviewer() -> service.Reviewer:
    return service.AiReviewer(get_ai_client(get_settings(), "AI review"))


Reviewer = Annotated[service.Reviewer, Depends(get_reviewer)]


@router.post(
    "/recipe-versions/{version_id}/ai-reviews", response_model=AiReviewResponse, status_code=201
)
def create_review(
    version_id: uuid.UUID,
    db: Db,
    user: CurrentUser,
    reviewer: Reviewer,
    body: ReviewRequest | None = None,
):
    """Ask the AI to review this version. Advice only: the recipe is not changed."""
    style = body.what_if_style if body else None
    return service.request_review(db, user, version_id, reviewer, style)


@router.post(
    "/ai-reviews/{review_id}/messages", response_model=ReviewMessageResponse, status_code=201
)
def ask_about_review(
    review_id: uuid.UUID, body: ReviewQuestion, db: Db, user: CurrentUser, reviewer: Reviewer
):
    """Ask a follow-up question about a review."""
    return service.ask_about_review(db, user, review_id, body.question, reviewer)


@router.get("/recipe-versions/{version_id}/ai-reviews", response_model=list[AiReviewResponse])
def list_reviews(version_id: uuid.UUID, db: Db, user: CurrentUser):
    return service.list_reviews(db, user, version_id)
