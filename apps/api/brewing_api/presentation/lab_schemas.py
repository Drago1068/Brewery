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


Packaging = Literal["keg", "bottle", "can", "other"]


class BatchUpdate(BaseModel):
    """Change a batch after brew day: packaging, final reading, the brewer's review.
    Only the fields sent are changed."""

    label: str | None = Field(default=None, min_length=1, max_length=160)
    brew_date: date | None = None
    og: Decimal | None = Field(default=None, ge=Decimal("0.990"), le=Decimal("1.200"))
    fg: Decimal | None = Field(default=None, ge=Decimal("0.980"), le=Decimal("1.200"))
    fermenter_volume_liters: Decimal | None = Field(default=None, gt=0)
    packaged_on: date | None = None
    packaging: Packaging | None = None
    notes: str | None = Field(default=None, max_length=4000)
    rating: int | None = Field(default=None, ge=1, le=5)
    review: str | None = Field(default=None, max_length=8000)


class BatchResponse(BatchCreate):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    packaging: str | None = None
    rating: int | None = None
    review: str | None = None
    # Filled on the batch list so the Brews and Batches screens can name each recipe.
    recipe_name: str | None = None
    version_number: int | None = None
    tasting_count: int = 0
    average_score: float | None = None
    best_score: int | None = None
    last_tasted_on: date | None = None
    awards: list[str] = Field(default_factory=list)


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


class ReadingCreate(BaseModel):
    """A fermentation reading typed in by the brewer."""

    gravity: Decimal | None = Field(default=None, ge=Decimal("0.980"), le=Decimal("1.200"))
    temperature_c: Decimal | None = Field(default=None, ge=-10, le=60)
    comment: str | None = Field(default=None, max_length=500)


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


class MashReading(BaseModel):
    """One temperature taken during a mash rest."""

    step: BrewDayKey
    at: datetime
    temperature_c: Decimal = Field(ge=0, le=100)


class ExtraTimer(BaseModel):
    """A timer the brewer added (vorlauf, hop stand, decoction boil...)."""

    name: str = Field(min_length=1, max_length=80)
    minutes: int = Field(ge=1, le=10080)


class BrewDayNote(BaseModel):
    at: datetime
    text: str = Field(min_length=1, max_length=2000)


class BrewDayUpdate(BaseModel):
    """Part of the brew-day record to change; a null value clears that key."""

    done: dict[BrewDayKey, datetime | None] = Field(default_factory=dict, max_length=100)
    timers: dict[BrewDayKey, datetime | None] = Field(default_factory=dict, max_length=100)
    paused: dict[BrewDayKey, datetime | None] = Field(default_factory=dict, max_length=100)
    readings: dict[BrewDayKey, MashReading | None] = Field(default_factory=dict, max_length=100)
    extra: dict[BrewDayKey, ExtraTimer | None] = Field(default_factory=dict, max_length=50)
    notes: dict[BrewDayKey, BrewDayNote | None] = Field(default_factory=dict, max_length=50)
    entries: dict[BrewDayKey, Decimal | None] = Field(default_factory=dict, max_length=20)
    today: date | None = Field(default=None, description="The phone's local date")
