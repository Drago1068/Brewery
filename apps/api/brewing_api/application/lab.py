"""Competition Lab: sensory targets, batches and tastings.

A tasting's total is computed from its section scores, never typed in, so a
sheet cannot disagree with itself.
"""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.errors import ConflictError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.application.lab_readings import set_fermenter
from brewing_api.application.planned_vs_actual import planned_vs_actual
from brewing_api.application.split_brew import share_brew_day
from brewing_api.domain.identity.models import User
from brewing_api.domain.lab.models import (
    SCORE_SECTIONS,
    LabBatch,
    SensoryTarget,
    Tasting,
)
from brewing_api.domain.recipes.models import Recipe, RecipeVersion


def _owned_version(db: Session, user: User, version_id: uuid.UUID) -> RecipeVersion:
    version = db.scalar(
        select(RecipeVersion)
        .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
        .where(RecipeVersion.id == version_id, Recipe.owner_id == user.id)
    )
    if version is None:
        raise NotFoundError("Recipe version not found")
    return version


def _owned_batch(db: Session, user: User, batch_id: uuid.UUID) -> LabBatch:
    batch = db.scalar(select(LabBatch).where(LabBatch.id == batch_id, LabBatch.owner_id == user.id))
    if batch is None:
        raise NotFoundError("Batch not found")
    return batch


def _total(command) -> int | None:
    scores = [getattr(command, f"{name}_score") for name in SCORE_SECTIONS]
    return sum(scores) if all(score is not None for score in scores) else None


def set_sensory_target(db: Session, user: User, version_id: uuid.UUID, command) -> SensoryTarget:
    _owned_version(db, user, version_id)
    target = db.scalar(select(SensoryTarget).where(SensoryTarget.recipe_version_id == version_id))
    values = command.model_dump()
    if target is None:
        target = SensoryTarget(owner_id=user.id, recipe_version_id=version_id, **values)
        db.add(target)
    else:
        for key, value in values.items():
            setattr(target, key, value)
    db.flush()
    audit(db, user.id, "SENSORY_TARGET_SET", "SensoryTarget", target.id)
    db.commit()
    db.refresh(target)
    return target


def get_sensory_target(db: Session, user: User, version_id: uuid.UUID) -> SensoryTarget:
    _owned_version(db, user, version_id)
    target = db.scalar(select(SensoryTarget).where(SensoryTarget.recipe_version_id == version_id))
    if target is None:
        raise NotFoundError("No sensory target for this recipe version")
    return target


def create_batch(db: Session, user: User, command) -> LabBatch:
    _owned_version(db, user, command.recipe_version_id)
    batch = LabBatch(owner_id=user.id, **command.model_dump())
    db.add(batch)
    db.flush()
    audit(db, user.id, "LAB_BATCH_CREATED", "LabBatch", batch.id)
    db.commit()
    db.refresh(batch)
    return batch


def update_batch(db: Session, user: User, batch_id: uuid.UUID, command) -> LabBatch:
    batch = _owned_batch(db, user, batch_id)
    for field in command.model_fields_set:
        if field == "fermenter":
            set_fermenter(db, batch, command.fermenter)
        else:
            setattr(batch, field, getattr(command, field))
    share_brew_day(db, batch)
    audit(
        db,
        user.id,
        "LAB_BATCH_UPDATED",
        "LabBatch",
        batch.id,
        {"fields": sorted(command.model_fields_set)},
    )
    db.commit()
    db.refresh(batch)
    return batch


def cancel_batch(db: Session, user: User, batch_id: uuid.UUID, reason: str | None) -> None:
    """Cancel brew: removes a batch that was started but never finished (with its brew-day
    progress and sensor readings). Packaged or tasted batches are kept; they are real results."""
    batch = _owned_batch(db, user, batch_id)
    if batch.packaged_on:
        raise ConflictError("This batch is packaged, so it can't be cancelled.", "BATCH_PACKAGED")
    if db.scalar(select(Tasting.id).where(Tasting.batch_id == batch.id).limit(1)):
        raise ConflictError("This batch has tastings, so it can't be cancelled.", "BATCH_TASTED")
    audit(
        db,
        user.id,
        "LAB_BATCH_CANCELLED",
        "LabBatch",
        batch.id,
        {"label": batch.label, "reason": (reason or "")[:500]},
    )
    db.delete(batch)
    db.commit()


def tasting_summaries(db: Session, batch_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict]:
    """Per batch: number of tastings, average and best full score, last date, award places."""
    summaries: dict[uuid.UUID, dict] = {}
    if not batch_ids:
        return summaries
    for tasting in db.scalars(select(Tasting).where(Tasting.batch_id.in_(batch_ids))):
        entry = summaries.setdefault(
            tasting.batch_id,
            {"tasting_count": 0, "scores": [], "last_tasted_on": None, "awards": []},
        )
        entry["tasting_count"] += 1
        if tasting.total_score is not None:
            entry["scores"].append(tasting.total_score)
        if entry["last_tasted_on"] is None or tasting.tasted_on > entry["last_tasted_on"]:
            entry["last_tasted_on"] = tasting.tasted_on
        if tasting.source == "competition" and tasting.place:
            entry["awards"].append(f"{tasting.place} · {tasting.competition}")
    for entry in summaries.values():
        scores = entry.pop("scores")
        entry["average_score"] = round(sum(scores) / len(scores), 1) if scores else None
        entry["best_score"] = max(scores) if scores else None
    return summaries


def list_batches(
    db: Session, user: User, recipe_version_id: uuid.UUID | None = None
) -> list[LabBatch]:
    query = select(LabBatch).where(LabBatch.owner_id == user.id)
    if recipe_version_id is not None:
        query = query.where(LabBatch.recipe_version_id == recipe_version_id)
    return list(db.scalars(query.order_by(LabBatch.brew_date.desc(), LabBatch.created_at.desc())))


def add_tasting(db: Session, user: User, batch_id: uuid.UUID, command) -> Tasting:
    _owned_batch(db, user, batch_id)
    tasting = Tasting(
        owner_id=user.id, batch_id=batch_id, total_score=_total(command), **command.model_dump()
    )
    db.add(tasting)
    db.flush()
    audit(db, user.id, "TASTING_RECORDED", "Tasting", tasting.id, {"source": tasting.source})
    db.commit()
    db.refresh(tasting)
    return tasting


def batch_detail(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    batch = _owned_batch(db, user, batch_id)
    version = db.get(RecipeVersion, batch.recipe_version_id)
    recipe = db.get(Recipe, version.recipe_id)
    target = db.scalar(select(SensoryTarget).where(SensoryTarget.recipe_version_id == version.id))
    tastings = list(
        db.scalars(
            select(Tasting)
            .where(Tasting.batch_id == batch.id)
            .order_by(Tasting.tasted_on, Tasting.created_at)
        )
    )
    return {
        "batch": batch,
        "recipe_name": recipe.name,
        "version_number": version.version_number,
        "sensory_target": target,
        "tastings": tastings,
        "planned_vs_actual": planned_vs_actual(version, batch),
    }
