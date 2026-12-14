import uuid

from fastapi import APIRouter

from brewing_api.application import lab as service
from brewing_api.domain.lab.models import OFF_FLAVORS, SCORE_SECTIONS, TASTING_SOURCES
from brewing_api.presentation.dependencies import CurrentUser, Db
from brewing_api.presentation.lab_schemas import (
    BatchCreate,
    BatchDetail,
    BatchResponse,
    SensoryTargetInput,
    SensoryTargetResponse,
    TastingCreate,
    TastingResponse,
)

router = APIRouter(prefix="/lab", tags=["lab"])


@router.get("/vocabulary")
def vocabulary(_user: CurrentUser) -> dict:
    return {
        "off_flavors": list(OFF_FLAVORS),
        "score_sections": SCORE_SECTIONS,
        "tasting_sources": list(TASTING_SOURCES),
    }


@router.put("/recipe-versions/{version_id}/sensory-target", response_model=SensoryTargetResponse)
def set_target(version_id: uuid.UUID, command: SensoryTargetInput, db: Db, user: CurrentUser):
    return service.set_sensory_target(db, user, version_id, command)


@router.get("/recipe-versions/{version_id}/sensory-target", response_model=SensoryTargetResponse)
def get_target(version_id: uuid.UUID, db: Db, user: CurrentUser):
    return service.get_sensory_target(db, user, version_id)


@router.post("/batches", response_model=BatchResponse, status_code=201)
def create_batch(command: BatchCreate, db: Db, user: CurrentUser):
    return service.create_batch(db, user, command)


@router.get("/batches", response_model=list[BatchResponse])
def list_batches(db: Db, user: CurrentUser, recipe_version_id: uuid.UUID | None = None):
    return service.list_batches(db, user, recipe_version_id)


@router.get("/batches/{batch_id}", response_model=BatchDetail)
def batch_detail(batch_id: uuid.UUID, db: Db, user: CurrentUser):
    return service.batch_detail(db, user, batch_id)


@router.post("/batches/{batch_id}/tastings", response_model=TastingResponse, status_code=201)
def add_tasting(batch_id: uuid.UUID, command: TastingCreate, db: Db, user: CurrentUser):
    return service.add_tasting(db, user, batch_id, command)
