import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from brewing_api.domain.lab.models import OFF_FLAVORS

OffFlavor = Literal[OFF_FLAVORS]  # type: ignore[valid-type]
Section = Literal["aroma", "appearance", "flavor", "mouthfeel", "overall"]


class Descriptor(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    intensity: int = Field(ge=0, le=5, description="0 absent to 5 dominant")


class SensoryTargetInput(BaseModel):
    summary: str | None = Field(default=None, max_length=2000)
    aroma: str | None = Field(default=None, max_length=2000)
    appearance: str | None = Field(default=None, max_length=2000)
    flavor: str | None = Field(default=None, max_length=2000)
    mouthfeel: str | None = Field(default=None, max_length=2000)
    descriptors: list[Descriptor] = Field(default_factory=list, max_length=40)


class SensoryTargetResponse(SensoryTargetInput):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    recipe_version_id: uuid.UUID


class BatchCreate(BaseModel):
    recipe_version_id: uuid.UUID
    label: str = Field(min_length=1, max_length=160)
    brew_date: date | None = None
    og: Decimal | None = Field(default=None, ge=Decimal("0.990"), le=Decimal("1.200"))
    fg: Decimal | None = Field(default=None, ge=Decimal("0.980"), le=Decimal("1.200"))
    fermenter_volume_liters: Decimal | None = Field(default=None, gt=0)
    packaged_on: date | None = None
    notes: str | None = Field(default=None, max_length=4000)


class BatchResponse(BatchCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    # Filled on the batch list so the Active Brews screen can name each recipe.
    recipe_name: str | None = None
    version_number: int | None = None


class TastingCreate(BaseModel):
    """One form for every tasting: the brewer's own, a panel's, or a judge's scoresheet."""

    source: Literal["self", "panel", "competition"] = "self"
    tasted_on: date
    taster: str = Field(min_length=1, max_length=120)
    blind: bool = False
    aroma_score: int | None = Field(default=None, ge=0, le=12)
    appearance_score: int | None = Field(default=None, ge=0, le=3)
    flavor_score: int | None = Field(default=None, ge=0, le=20)
    mouthfeel_score: int | None = Field(default=None, ge=0, le=5)
    overall_score: int | None = Field(default=None, ge=0, le=10)
    off_flavors: list[OffFlavor] = Field(default_factory=list)
    comments: dict[Section, str] = Field(default_factory=dict)
    target_match: int | None = Field(
        default=None, ge=1, le=5, description="1 nothing like the target, 5 exactly on target"
    )
    competition: str | None = Field(default=None, max_length=200)
    judge_rank: str | None = Field(default=None, max_length=60)
    place: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=4000)

    @field_validator("off_flavors")
    @classmethod
    def unique(cls, value: list[str]) -> list[str]:
        return sorted(set(value))

    @field_validator("comments")
    @classmethod
    def comment_length(cls, value: dict[str, str]) -> dict[str, str]:
        for text in value.values():
            if len(text) > 4000:
                raise ValueError("Each comment is limited to 4000 characters")
        return value

    @model_validator(mode="after")
    def competition_named(self) -> "TastingCreate":
        if self.source == "competition" and not self.competition:
            raise ValueError("A competition scoresheet needs the competition name")
        return self


class TastingResponse(TastingCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    batch_id: uuid.UUID
    total_score: int | None


class BatchDetail(BaseModel):
    batch: BatchResponse
    recipe_name: str
    version_number: int
    sensory_target: SensoryTargetResponse | None
    tastings: list[TastingResponse]
    planned_vs_actual: dict


class ReadingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    taken_at: datetime
    gravity: Decimal | None
    temperature_c: Decimal | None
    source: str
    device: str | None
    comment: str | None


BrewDayKey = Annotated[str, StringConstraints(min_length=1, max_length=40)]


class BrewDayUpdate(BaseModel):
    """Part of the brew-day record to change; a null value clears that key."""

    done: dict[BrewDayKey, datetime | None] = Field(default_factory=dict, max_length=100)
    timers: dict[BrewDayKey, datetime | None] = Field(default_factory=dict, max_length=100)
    entries: dict[BrewDayKey, Decimal | None] = Field(default_factory=dict, max_length=20)
    today: date | None = Field(default=None, description="The phone's local date")
