"""Per-recipe process sections, modelled on BeerSmith's recipe tabs: mash steps,
fermentation schedule, carbonation, yeast starter and water.

Mash steps live in recipe_process_steps (the brew-day checklist reads them); the rest
is one RecipeProcessDetail row per version. Values are stored canonical (C, L); the
derived numbers (strike water, keg pressure, priming sugar, cells, salts) are
calculated in the web app from these inputs, so nothing here goes stale.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.errors import NotFoundError
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.recipes.models import (
    RecipeProcessDetail,
    RecipeProcessStep,
    RecipeVersion,
    WaterProfileTarget,
)

SECTIONS = ("fermentation", "carbonation", "yeast_starter", "water")
IONS = ("calcium", "magnesium", "sodium", "sulfate", "chloride", "bicarbonate")


def _s(value) -> str | None:
    return None if value is None else str(value)


def get_detail(db: Session, version_id: uuid.UUID) -> RecipeProcessDetail | None:
    return db.scalar(
        select(RecipeProcessDetail).where(RecipeProcessDetail.recipe_version_id == version_id)
    )


def copy_detail(db: Session, source_id: uuid.UUID, target_id: uuid.UUID) -> None:
    detail = get_detail(db, source_id)
    if detail is not None:
        db.add(
            RecipeProcessDetail(
                recipe_version_id=target_id,
                **{name: getattr(detail, name) for name in SECTIONS},
            )
        )


def _mash_steps(db: Session, version_id: uuid.UUID) -> list[RecipeProcessStep]:
    return list(
        db.scalars(
            select(RecipeProcessStep)
            .where(
                RecipeProcessStep.recipe_version_id == version_id,
                RecipeProcessStep.step_type == "MASH",
            )
            .order_by(RecipeProcessStep.sequence)
        )
    )


def _legacy_water(db: Session, version_id: uuid.UUID) -> dict | None:
    target = db.scalar(
        select(WaterProfileTarget).where(WaterProfileTarget.recipe_version_id == version_id)
    )
    if target is None:
        return None
    return {
        "profile_name": None,
        "target": {ion: _s(getattr(target, f"{ion}_ppm")) for ion in IONS},
        "source_name": None,
        "source": None,
    }


def process_view(db: Session, version: RecipeVersion) -> dict:
    """Everything the recipe page shows for the process tabs. A section the brewer
    never filled in is None (the page offers defaults)."""
    equipment = (
        db.get(EquipmentProfile, version.equipment_profile_id)
        if version.equipment_profile_id
        else None
    )
    detail = get_detail(db, version.id)
    mash_temperature = version.target_mash_temperature
    if mash_temperature is not None and version.mash_temperature_unit == "degF":
        mash_temperature = (mash_temperature - 32) * 5 / 9
    steps = [
        {
            "name": step.name,
            "temperature_c": _s(step.temperature_c),
            "minutes": step.duration_minutes,
        }
        for step in _mash_steps(db, version.id)
    ]
    if not steps and mash_temperature is not None:
        # Recipes made before mash steps existed: one rest at the version's target.
        steps = [
            {
                "name": "Mash rest",
                "temperature_c": _s(round(Decimal(mash_temperature), 2)),
                "minutes": version.planned_mash_duration_minutes,
            }
        ]
    carbonation = dict(detail.carbonation) if detail and detail.carbonation else None
    if carbonation is not None and version.target_carbonation_volumes is not None:
        carbonation["volumes"] = _s(version.target_carbonation_volumes)
    return {
        "equipment": None if equipment is None else {"id": equipment.id, "name": equipment.name},
        "target_carbonation_volumes": _s(version.target_carbonation_volumes),
        "mash": {"ph": _s(version.target_mash_ph), "steps": steps},
        "fermentation": detail.fermentation if detail else None,
        "carbonation": carbonation,
        "yeast_starter": detail.yeast_starter if detail else None,
        "water": (detail.water if detail and detail.water else None)
        or _legacy_water(db, version.id),
    }


def _replace_mash_steps(db: Session, version: RecipeVersion, steps: list) -> None:
    """New mash steps first, then the version's other steps in their old order."""
    existing = list(
        db.scalars(
            select(RecipeProcessStep)
            .where(RecipeProcessStep.recipe_version_id == version.id)
            .order_by(RecipeProcessStep.sequence)
        )
    )
    others = [step for step in existing if step.step_type != "MASH"]
    for step in existing:
        if step.step_type == "MASH":
            db.delete(step)
    for index, step in enumerate(others):
        step.sequence = 10000 + index  # out of the way of the unique (version, sequence)
    db.flush()
    for index, step in enumerate(steps):
        db.add(
            RecipeProcessStep(
                recipe_version_id=version.id,
                step_type="MASH",
                sequence=index,
                name=step.name.strip()[:160],
                duration_minutes=step.minutes,
                temperature_c=step.temperature_c,
                details={"temperature_f": str(round(step.temperature_c * 9 / 5 + 32, 1))},
            )
        )
    for index, step in enumerate(others):
        step.sequence = len(steps) + index
    db.flush()
    if steps:
        first = steps[0]
        version.target_mash_temperature = round(first.temperature_c * 9 / 5 + 32, 2)
        version.mash_temperature_unit = "degF"
        version.planned_mash_duration_minutes = max(1, sum(step.minutes for step in steps))
        version.calculation_inputs = {
            **(version.calculation_inputs or {}),
            "mash_temperature_c": str(first.temperature_c),
        }


def apply_process(db: Session, user: User, version: RecipeVersion, command) -> None:
    """Apply the process fields an edit sent (only those it sent) to the new version.
    Call after the source's steps and details were copied, before recalculating."""
    sent = command.model_fields_set
    if "equipment_profile_id" in sent and command.equipment_profile_id is not None:
        equipment = db.get(EquipmentProfile, command.equipment_profile_id)
        if equipment is None or equipment.owner_id != user.id:
            raise NotFoundError("Equipment profile not found")
        version.equipment_profile_id = equipment.id
    if "target_mash_ph" in sent:
        version.target_mash_ph = command.target_mash_ph
    if "mash_steps" in sent and command.mash_steps is not None:
        _replace_mash_steps(db, version, command.mash_steps)
    if "carbonation" in sent and command.carbonation is not None:
        version.target_carbonation_volumes = command.carbonation.volumes
    changed = {name: getattr(command, name) for name in SECTIONS if name in sent}
    if not changed:
        return
    detail = get_detail(db, version.id)
    if detail is None:
        detail = RecipeProcessDetail(recipe_version_id=version.id)
        db.add(detail)
    for name, value in changed.items():
        setattr(detail, name, None if value is None else value.model_dump(mode="json"))
    db.flush()
