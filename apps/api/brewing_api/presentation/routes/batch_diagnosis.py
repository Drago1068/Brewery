import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from brewing_api.application import batch_diagnosis as service
from brewing_api.application.errors import DomainError
from brewing_api.platform.config import get_settings
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(prefix="/lab", tags=["ai diagnosis"])


class DiagnosisResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    batch_id: uuid.UUID
    recipe_version_id: uuid.UUID
    created_at: datetime
    model: str
    diagnosis: service.Diagnosis
    draft: list[dict]
    accepted_version_id: uuid.UUID | None


def get_diagnoser() -> service.Diagnoser:
    settings = get_settings()
    if not settings.anthropic_api_key:
        raise DomainError(
            "AI diagnosis is off. Set ANTHROPIC_API_KEY on the server to turn it on.",
            503,
            code="AI_REVIEW_OFF",
        )
    return service.AnthropicDiagnoser(settings.anthropic_api_key, settings.ai_review_model)


Diagnoser = Annotated[service.Diagnoser, Depends(get_diagnoser)]


@router.post("/batches/{batch_id}/diagnoses", response_model=DiagnosisResponse, status_code=201)
def create_diagnosis(batch_id: uuid.UUID, db: Db, user: CurrentUser, diagnoser: Diagnoser):
    """Ask the AI why this batch came out as it did and draft the next version.
    Nothing in the recipe changes until you save the draft as a new version."""
    return service.request_diagnosis(db, user, batch_id, diagnoser)


@router.get("/batches/{batch_id}/diagnoses", response_model=list[DiagnosisResponse])
def list_diagnoses(batch_id: uuid.UUID, db: Db, user: CurrentUser):
    return service.list_diagnoses(db, user, batch_id)


@router.get("/diagnoses/{diagnosis_id}", response_model=DiagnosisResponse)
def get_diagnosis(diagnosis_id: uuid.UUID, db: Db, user: CurrentUser):
    return service.get_diagnosis(db, user, diagnosis_id)
