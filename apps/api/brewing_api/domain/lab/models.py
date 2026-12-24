import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from brewing_api.domain.common import UuidTimestampMixin
from brewing_api.platform.database import Base
from brewing_api.platform.time import utc_now

# BJCP 50-point scoresheet: section -> maximum points.
SCORE_SECTIONS = {
    "aroma": 12,
    "appearance": 3,
    "flavor": 20,
    "mouthfeel": 5,
    "overall": 10,
}

# Off-flavor descriptors from the BJCP beer scoresheet.
OFF_FLAVORS = (
    "acetaldehyde",
    "alcoholic",
    "astringent",
    "diacetyl",
    "dms",
    "estery",
    "grassy",
    "light_struck",
    "metallic",
    "musty",
    "oxidized",
    "phenolic",
    "solvent",
    "sour_acidic",
    "sulfur",
    "vegetal",
    "yeasty",
)


class SensoryTarget(UuidTimestampMixin, Base):
    """What a recipe version should taste like; tastings are scored against it."""

    __tablename__ = "lab_sensory_targets"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recipe_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("recipe_versions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    summary: Mapped[str | None] = mapped_column(Text)
    aroma: Mapped[str | None] = mapped_column(Text)
    appearance: Mapped[str | None] = mapped_column(Text)
    flavor: Mapped[str | None] = mapped_column(Text)
    mouthfeel: Mapped[str | None] = mapped_column(Text)
    descriptors: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )


# Who scored a tasting: the brewer, a tasting panel, or a competition judge.
TASTING_SOURCES = ("self", "panel", "competition")


class LabBatch(UuidTimestampMixin, Base):
    """One brew of one recipe version, entered by hand."""

    __tablename__ = "lab_batches"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recipe_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("recipe_versions.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    brew_date: Mapped[date | None] = mapped_column(Date)
    og: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    fg: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    fermenter_volume_liters: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    packaged_on: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    # Secret in the logging URL a hydrometer posts to (no login on the device).
    ingest_token: Mapped[str | None] = mapped_column(String(64), unique=True)
    # Brew-day progress: steps done, timer starts and readings (see brew_day_checklist).
    brew_day: Mapped[dict | None] = mapped_column(JSON)
    # The brewer's own verdict once it is packaged: 1-5 stars and a written review.
    rating: Mapped[int | None] = mapped_column(Integer)
    review: Mapped[str | None] = mapped_column(Text)
    packaging: Mapped[str | None] = mapped_column(String(16))
    # Fermenter number or name ("3", "FV2"); each reading keeps the one it was taken in.
    fermenter: Mapped[str | None] = mapped_column(String(40))
    # Split brew day: this fermenter's part of the wort (0.5), and for the second
    # fermenter the batch whose brew day made it (see split_brew).
    wort_share: Mapped[Decimal | None] = mapped_column(Numeric(4, 3))
    brewed_with_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("lab_batches.id", ondelete="SET NULL"), index=True
    )


class Tasting(UuidTimestampMixin, Base):
    """One scored tasting of a batch: the brewer's own, a panel member's, or a
    competition judge's scoresheet (comments kept word for word)."""

    __tablename__ = "lab_tastings"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lab_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source: Mapped[str] = mapped_column(String(16), default="self", nullable=False)
    tasted_on: Mapped[date] = mapped_column(Date, nullable=False)
    taster: Mapped[str] = mapped_column(String(120), nullable=False)
    blind: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    aroma_score: Mapped[int | None] = mapped_column(Integer)
    appearance_score: Mapped[int | None] = mapped_column(Integer)
    flavor_score: Mapped[int | None] = mapped_column(Integer)
    mouthfeel_score: Mapped[int | None] = mapped_column(Integer)
    overall_score: Mapped[int | None] = mapped_column(Integer)
    total_score: Mapped[int | None] = mapped_column(Integer)
    off_flavors: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    comments: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    target_match: Mapped[int | None] = mapped_column(Integer)
    competition: Mapped[str | None] = mapped_column(String(200))
    judge_rank: Mapped[str | None] = mapped_column(String(60))
    place: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)


class LabReading(UuidTimestampMixin, Base):
    """One gravity/temperature reading of a batch, from a device such as a Tilt."""

    __tablename__ = "lab_readings"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lab_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    taken_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    gravity: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    temperature_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    source: Mapped[str] = mapped_column(String(24), nullable=False)
    device: Mapped[str | None] = mapped_column(String(60))
    fermenter: Mapped[str | None] = mapped_column(String(40))
    comment: Mapped[str | None] = mapped_column(Text)
    raw: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)


# Quality-control tasting panels (pro brewery): true-to-brand or triangle test.
QA_PANEL_KINDS = ("true_to_brand", "triangle")


class QaPanel(UuidTimestampMixin, Base):
    """One QA tasting session for a batch. A triangle test compares it with another
    batch (or any reference beer named in setup); `setup` holds the coded cups per seat."""

    __tablename__ = "qa_panels"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lab_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    held_on: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(12), default="open", nullable=False)
    pass_percent: Mapped[int] = mapped_column(Integer, default=80, nullable=False)
    setup: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class QaResponse(UuidTimestampMixin, Base):
    """One taster's answer on a QA panel (kept word for word, never edited)."""

    __tablename__ = "qa_panel_responses"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    panel_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("qa_panels.id", ondelete="CASCADE"), index=True, nullable=False
    )
    taster: Mapped[str] = mapped_column(String(120), nullable=False)
    seat: Mapped[int | None] = mapped_column(Integer)
    true_to_brand: Mapped[bool | None] = mapped_column(Boolean)
    picked_code: Mapped[str | None] = mapped_column(String(8))
    correct: Mapped[bool | None] = mapped_column(Boolean)
    # Triangle: which they liked better, the "odd" cup, the "pair", or "none".
    preference: Mapped[str | None] = mapped_column(String(8))
    off_flavors: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)


class Experiment(UuidTimestampMixin, Base):
    """A planned experiment: a recipe brewed as it is (control) and with one thing changed
    (variant), compared blind, ending in the brewer's decision."""

    __tablename__ = "lab_experiments"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    # What the brewer expects the change to do, written down before tasting.
    expectation: Mapped[str | None] = mapped_column(Text)
    # {"kind": ..., "text": "Citra dry hop 4.00 oz to 8.00 oz"}
    change: Mapped[dict] = mapped_column(JSON, nullable=False)
    # "split": one brew day, two fermenters. "separate": two brew days.
    design: Mapped[str] = mapped_column(String(12), nullable=False)
    planned_tasters: Mapped[int] = mapped_column(Integer, nullable=False)
    control_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("recipe_versions.id", ondelete="RESTRICT"), nullable=False
    )
    variant_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("recipe_versions.id", ondelete="RESTRICT"), nullable=False
    )
    control_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("lab_batches.id", ondelete="SET NULL"), index=True
    )
    variant_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("lab_batches.id", ondelete="SET NULL"), index=True
    )
    decision: Mapped[str | None] = mapped_column(String(16))
    conclusion: Mapped[str | None] = mapped_column(Text)
    decided_on: Mapped[date | None] = mapped_column(Date)
    # The copy saved when the decision made the chosen version current again.
    result_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("recipe_versions.id", ondelete="SET NULL")
    )
