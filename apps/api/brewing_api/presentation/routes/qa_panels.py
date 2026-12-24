import uuid
from datetime import date
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field

from brewing_api.application import qa_panels as service
from brewing_api.domain.lab.models import OFF_FLAVORS
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(prefix="/lab", tags=["qa panels"])

OffFlavor = Literal[OFF_FLAVORS]  # type: ignore[valid-type]


class QaPanelCreate(BaseModel):
    kind: Literal["true_to_brand", "triangle"]
    title: str | None = Field(default=None, max_length=160)
    held_on: date | None = None
    pass_percent: int = Field(default=80, ge=1, le=100)
    seats: int = Field(default=12, ge=3, le=60)
    compare_batch_id: uuid.UUID | None = None
    compare_label: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=4000)


class QaPanelUpdate(BaseModel):
    status: Literal["open", "closed"] | None = None
    title: str | None = Field(default=None, min_length=1, max_length=160)
    pass_percent: int | None = Field(default=None, ge=1, le=100)
    notes: str | None = Field(default=None, max_length=4000)


class QaAnswer(BaseModel):
    taster: str = Field(min_length=1, max_length=120)
    true_to_brand: bool | None = None
    seat: int | None = Field(default=None, ge=1, le=60)
    picked_code: str | None = Field(default=None, max_length=8)
    preference: Literal["odd", "pair", "none"] | None = None
    off_flavors: list[OffFlavor] = Field(default_factory=list, max_length=len(OFF_FLAVORS))
    comment: str | None = Field(default=None, max_length=2000)


@router.post("/batches/{batch_id}/qa-panels", status_code=status.HTTP_201_CREATED)
def create_panel(batch_id: uuid.UUID, command: QaPanelCreate, db: Db, user: CurrentUser) -> dict:
    """Start a true-to-brand or triangle tasting panel for a batch."""
    return service.create_panel(db, user, batch_id, command)


@router.get("/qa-panels")
def list_panels(db: Db, user: CurrentUser, batch_id: uuid.UUID | None = None) -> list[dict]:
    return service.list_panels(db, user, batch_id)


@router.get("/triangle-odds")
def triangle_odds(_user: CurrentUser) -> list[dict]:
    """Per number of tasters: how many must be right, and how often the test would show a
    difference that half of people can taste."""
    return [service.triangle_odds(count) for count in range(3, 61)]


@router.get("/qa-panels/{panel_id}")
def get_panel(panel_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    return service.panel_detail(db, user, panel_id)


@router.patch("/qa-panels/{panel_id}")
def update_panel(panel_id: uuid.UUID, command: QaPanelUpdate, db: Db, user: CurrentUser) -> dict:
    return service.update_panel(db, user, panel_id, command)


@router.delete("/qa-panels/{panel_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_panel(panel_id: uuid.UUID, db: Db, user: CurrentUser) -> Response:
    service.delete_panel(db, user, panel_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/qa-panels/{panel_id}/responses", status_code=status.HTTP_201_CREATED)
def add_response(panel_id: uuid.UUID, command: QaAnswer, db: Db, user: CurrentUser) -> dict:
    """One taster's answer; returns the panel with the updated result."""
    return service.add_response(db, user, panel_id, command)
