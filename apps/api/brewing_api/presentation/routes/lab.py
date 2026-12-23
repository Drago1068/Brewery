import json
import uuid

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from brewing_api.application import (
    brew_day_checklist,
    brew_day_move,
    fermentation,
    lab_readings,
)
from brewing_api.application import lab as service
from brewing_api.application.errors import DomainError
from brewing_api.domain.lab.models import OFF_FLAVORS, SCORE_SECTIONS, TASTING_SOURCES
from brewing_api.domain.recipes.models import Recipe, RecipeVersion
from brewing_api.presentation.dependencies import CurrentUser, Db
from brewing_api.presentation.lab_schemas import (
    BatchCreate,
    BatchDetail,
    BatchResponse,
    BatchUpdate,
    BrewDayUpdate,
    FermentationDetail,
    FermentationOverview,
    FermentationStart,
    ReadingCreate,
    ReadingImport,
    ReadingResponse,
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
    batches = service.list_batches(db, user, recipe_version_id)
    names = (
        {
            version_id: (name, number)
            for version_id, name, number in db.execute(
                select(RecipeVersion.id, Recipe.name, RecipeVersion.version_number)
                .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
                .where(RecipeVersion.id.in_({batch.recipe_version_id for batch in batches}))
            )
        }
        if batches
        else {}
    )
    summaries = service.tasting_summaries(db, [batch.id for batch in batches])
    stages = fermentation.stages(db, batches)
    out = []
    for batch in batches:
        item = BatchResponse.model_validate(batch)
        item.stage = stages[batch.id]
        item.recipe_name, item.version_number = names.get(batch.recipe_version_id, (None, None))
        for key, value in summaries.get(batch.id, {}).items():
            setattr(item, key, value)
        out.append(item)
    return out


@router.patch("/batches/{batch_id}", response_model=BatchResponse)
def update_batch(batch_id: uuid.UUID, command: BatchUpdate, db: Db, user: CurrentUser):
    return service.update_batch(db, user, batch_id, command)


@router.delete("/batches/{batch_id}", status_code=204)
def cancel_batch(batch_id: uuid.UUID, db: Db, user: CurrentUser, reason: str | None = None):
    service.cancel_batch(db, user, batch_id, reason)
    return Response(status_code=204)


@router.get("/batches/{batch_id}", response_model=BatchDetail)
def batch_detail(batch_id: uuid.UUID, db: Db, user: CurrentUser):
    return service.batch_detail(db, user, batch_id)


@router.post("/batches/{batch_id}/tastings", response_model=TastingResponse, status_code=201)
def add_tasting(batch_id: uuid.UUID, command: TastingCreate, db: Db, user: CurrentUser):
    return service.add_tasting(db, user, batch_id, command)


@router.get("/batches/{batch_id}/brew-day")
def brew_day(batch_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    """The brew-day checklist for this batch, with what has been done so far."""
    return brew_day_checklist.checklist(db, user, batch_id)


@router.get("/batches/{batch_id}/brew-day/alarms.ics")
def brew_day_alarms(batch_id: uuid.UUID, db: Db, user: CurrentUser) -> Response:
    """Calendar alerts for the coming additions, so the phone sounds them when locked."""
    return Response(
        brew_day_checklist.alarms_ics(db, user, batch_id),
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="brew-day-alarms.ics"'},
    )


@router.patch("/batches/{batch_id}/brew-day")
def update_brew_day(batch_id: uuid.UUID, command: BrewDayUpdate, db: Db, user: CurrentUser) -> dict:
    return brew_day_checklist.update(db, user, batch_id, command)


@router.post("/batches/{batch_id}/tilt-link")
def tilt_link(batch_id: uuid.UUID, db: Db, user: CurrentUser, renew: bool = False) -> dict:
    """The secret URL path a Tilt app posts this batch's readings to."""
    return lab_readings.tilt_link(db, user, batch_id, renew)


@router.get("/batches/{batch_id}/readings", response_model=list[ReadingResponse])
def readings(batch_id: uuid.UUID, db: Db, user: CurrentUser):
    return lab_readings.list_readings(db, user, batch_id)


@router.post("/batches/{batch_id}/readings", response_model=ReadingResponse, status_code=201)
def add_reading(batch_id: uuid.UUID, command: ReadingCreate, db: Db, user: CurrentUser):
    return lab_readings.add_reading(db, user, batch_id, command)


@router.post("/batches/{batch_id}/readings/import", status_code=201)
def import_readings(batch_id: uuid.UUID, command: ReadingImport, db: Db, user: CurrentUser) -> dict:
    return lab_readings.import_readings(db, user, batch_id, command.readings)


@router.delete("/batches/{batch_id}/readings/import", status_code=204)
def delete_imported(batch_id: uuid.UUID, db: Db, user: CurrentUser) -> None:
    lab_readings.delete_imported(db, user, batch_id)


@router.delete("/batches/{batch_id}/readings/{reading_id}", status_code=204)
def delete_reading(batch_id: uuid.UUID, reading_id: uuid.UUID, db: Db, user: CurrentUser) -> None:
    lab_readings.delete_reading(db, user, batch_id, reading_id)


@router.get("/fermentations", response_model=FermentationOverview)
def fermentations(db: Db, user: CurrentUser):
    """Everything in a fermenter, with its forecast."""
    return fermentation.overview(db, user)


@router.get("/batches/{batch_id}/fermentation", response_model=FermentationDetail)
def fermentation_detail(batch_id: uuid.UUID, db: Db, user: CurrentUser):
    return fermentation.detail(db, user, batch_id)


@router.post("/batches/{batch_id}/fermentation/start", response_model=FermentationDetail)
def start_fermentation(batch_id: uuid.UUID, command: FermentationStart, db: Db, user: CurrentUser):
    return fermentation.start(db, user, batch_id, command)


@router.post("/batches/from-fermentation/{session_id}", status_code=201)
def move_fermentation(session_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    """Carry an open worksheet from the old fermentation screen over to the new one."""
    return {"id": brew_day_move.move_fermentation(db, user, session_id)}


@router.post("/batches/from-session/{session_id}", status_code=201)
def move_session(session_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    """Carry an open guided brew session over to the brew-day screen."""
    return {"id": brew_day_move.move_session(db, user, session_id)}


@router.post("/ingest/tilt/{token}", status_code=201)
async def ingest_tilt(token: str, request: Request, db: Db, unit: str | None = None) -> dict:
    """Tilt app / TiltBridge custom cloud URL. Form or JSON body; no login."""
    content_type = request.headers.get("content-type", "")
    if "json" in content_type:
        try:
            payload = json.loads(await request.body() or b"{}")
        except ValueError as exc:
            raise DomainError("Body is not JSON", 422) from exc
    else:
        payload = dict(await request.form())
    if not isinstance(payload, dict):
        raise DomainError("Expected an object", 422)
    reading = lab_readings.ingest_tilt(db, token, payload, unit)
    return {"ok": True, "taken_at": reading.taken_at.isoformat()}
