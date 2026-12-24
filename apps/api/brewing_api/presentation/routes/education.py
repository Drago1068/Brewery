import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from brewing_api.application import education as service
from brewing_api.presentation.dependencies import CurrentPerson, CurrentUser, Db

router = APIRouter(prefix="/education", tags=["education"])


class PlacementSubmission(BaseModel):
    answers: dict[str, int | None] = Field(
        description="Question id to the index of the chosen option, or null for I don't know"
    )


class PlacementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    created_at: datetime
    quiz_version: str
    overall_level: str
    topic_results: list[dict]


@router.get("/placement/quiz")
def placement_quiz(_user: CurrentUser) -> dict:
    return service.quiz()


@router.post("/placement", response_model=PlacementResponse, status_code=201)
def submit_placement(command: PlacementSubmission, db: Db, person: CurrentPerson):
    return service.submit(db, person, command.answers)


@router.get("/placement/latest", response_model=PlacementResponse)
def latest_placement(db: Db, person: CurrentPerson):
    return service.latest(db, person)
