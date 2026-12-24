import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, Field

from brewing_api.application import experiments as service
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(prefix="/lab/experiments", tags=["experiments"])


class RecipeLine(BaseModel):
    """Points at one ingredient line of the control version."""

    ingredient_id: uuid.UUID
    use_stage: str = Field(max_length=40)
    timing_minutes: int | None = None
    amount: Decimal


class AmountChange(BaseModel):
    kind: Literal["ingredient_amount"]
    line: RecipeLine
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=4)


class TimeChange(BaseModel):
    kind: Literal["ingredient_time"]
    line: RecipeLine
    minutes: int = Field(ge=0, le=10080)


class SwapChange(BaseModel):
    kind: Literal["swap_ingredient"]
    line: RecipeLine
    ingredient_id: uuid.UUID


class RemoveChange(BaseModel):
    kind: Literal["remove_ingredient"]
    line: RecipeLine


class MashTemperatureChange(BaseModel):
    kind: Literal["mash_temperature"]
    step: int = Field(ge=1, le=12)
    temperature_c: Decimal = Field(ge=30, le=80, max_digits=6, decimal_places=2)


class FermentTemperatureChange(BaseModel):
    kind: Literal["fermentation_temperature"]
    step: int = Field(ge=1, le=10)
    temperature_c: Decimal = Field(ge=-2, le=45, max_digits=6, decimal_places=2)


class MashPhChange(BaseModel):
    kind: Literal["mash_ph"]
    ph: Decimal = Field(ge=4, le=7, max_digits=4, decimal_places=2)


class ProcessChange(BaseModel):
    """Something the recipe doesn't hold, such as how the beer is transferred."""

    kind: Literal["process"]
    text: str = Field(min_length=3, max_length=200)


class VersionChange(BaseModel):
    """Two versions that are already saved, or another round of an earlier experiment."""

    kind: Literal["version"]
    version_id: uuid.UUID


Change = Annotated[
    AmountChange
    | TimeChange
    | SwapChange
    | RemoveChange
    | MashTemperatureChange
    | FermentTemperatureChange
    | MashPhChange
    | ProcessChange
    | VersionChange,
    Field(discriminator="kind"),
]


class ExperimentCreate(BaseModel):
    control_version_id: uuid.UUID
    change: Change
    design: Literal["split", "separate"]
    title: str | None = Field(default=None, max_length=160)
    expectation: str | None = Field(default=None, max_length=2000)
    planned_tasters: int = Field(default=12, ge=3, le=60)
    # A finished or running batch of the control version to test against.
    control_batch_id: uuid.UUID | None = None


class ExperimentUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    expectation: str | None = Field(default=None, max_length=2000)
    planned_tasters: int | None = Field(default=None, ge=3, le=60)
    decision: Literal["use_change", "keep_original", "repeat"] | None = None
    conclusion: str | None = Field(default=None, max_length=4000)
    decided_on: date | None = None
    make_current: bool = False


class ExperimentBatch(BaseModel):
    arm: Literal["control", "variant"]
    batch_id: uuid.UUID | None = None


@router.post("", status_code=status.HTTP_201_CREATED)
def create(command: ExperimentCreate, db: Db, user: CurrentUser) -> dict:
    """Save the changed recipe version and set up both batches."""
    return service.create_experiment(db, user, command)


@router.get("")
def list_all(db: Db, user: CurrentUser, batch_id: uuid.UUID | None = None) -> list[dict]:
    return service.list_experiments(db, user, batch_id)


@router.get("/{experiment_id}")
def detail(experiment_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    return service.experiment_detail(db, user, experiment_id)


@router.patch("/{experiment_id}")
def update(experiment_id: uuid.UUID, command: ExperimentUpdate, db: Db, user: CurrentUser) -> dict:
    return service.update_experiment(db, user, experiment_id, command)


@router.post("/{experiment_id}/batches")
def set_batch(
    experiment_id: uuid.UUID, command: ExperimentBatch, db: Db, user: CurrentUser
) -> dict:
    return service.set_batch(db, user, experiment_id, command)


@router.delete("/{experiment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(experiment_id: uuid.UUID, db: Db, user: CurrentUser) -> Response:
    service.delete_experiment(db, user, experiment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
