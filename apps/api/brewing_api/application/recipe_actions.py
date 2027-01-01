"""Recipe list actions modelled on Brewfather and BeerSmith: copy, edit (always saved
as a new version, old versions stay read-only), and delete (refused once brewed)."""

import uuid
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from brewing_api.application.batch_diagnosis import mark_accepted
from brewing_api.application.brewing_core import (
    _calculate,
    _equipment_snapshot,
    _ingredient_and_unit,
)
from brewing_api.application.errors import ConflictError, DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.application.recipe_process import apply_process, copy_detail
from brewing_api.application.recipes import get_owned_version
from brewing_api.domain.ai.models import AiReview
from brewing_api.domain.brew_sessions.models import BrewSession
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.inventory.models import InventoryReservation
from brewing_api.domain.lab.models import Experiment, LabBatch, SensoryTarget
from brewing_api.domain.recipes.models import (
    Recipe,
    RecipeIngredient,
    RecipeProcessDetail,
    RecipeProcessStep,
    RecipeVersion,
    WaterProfileTarget,
)

# Version columns carried over unchanged when a version is copied.
_VERSION_FIELDS = (
    "target_mash_temperature",
    "mash_temperature_unit",
    "target_mash_ph",
    "mash_ph_tolerance",
    "target_mash_gravity",
    "mash_gravity_tolerance",
    "planned_mash_duration_minutes",
    "equipment_profile_id",
    "style_name",
    "bjcp_category",
    "batch_size_liters",
    "target_og",
    "target_fg",
    "target_abv_percent",
    "target_ibu",
    "target_color_srm",
    "target_carbonation_volumes",
    "boil_duration_minutes",
    "apparent_attenuation",
    "equipment_snapshot",
    "calculation_inputs",
    "calculation_outputs",
    "model_versions",
    "notes",
)
_LINE_FIELDS = (
    "ingredient_id",
    "ingredient_lot_id",
    "amount",
    "unit",
    "use_stage",
    "timing_minutes",
    "percentage",
    "hop_alpha_acid_percent",
    "whirlpool_temperature_c",
    "notes",
)

DEFAULT_MASH_RATIO = Decimal("2.6")
DEFAULT_GRAIN_C = Decimal("20")
DEFAULT_MASH_C = Decimal("66.67")
DEFAULT_CARBONATION = Decimal("2.4")
DEFAULT_ATTENUATION = Decimal("0.75")


def _owned_recipe(db: Session, user: User, recipe_id: uuid.UUID) -> Recipe:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None or recipe.owner_id != user.id:
        raise NotFoundError("Recipe not found")
    return recipe


def _brewed_counts(db: Session, version_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    """Batches, brew sessions, stock reservations and experiments per version (anything that
    makes a version part of the brewing record)."""
    counts: dict[uuid.UUID, int] = {version_id: 0 for version_id in version_ids}
    if not version_ids:
        return counts
    for model in (LabBatch, BrewSession, InventoryReservation):
        rows = db.execute(
            select(model.recipe_version_id, func.count())
            .where(model.recipe_version_id.in_(version_ids))
            .group_by(model.recipe_version_id)
        )
        for version_id, count in rows:
            counts[version_id] += count
    for column in (Experiment.control_version_id, Experiment.variant_version_id):
        for version_id in db.scalars(select(column).where(column.in_(version_ids))):
            counts[version_id] += 1
    return counts


def _copy_children(db: Session, source: RecipeVersion, target: RecipeVersion, lines: bool) -> None:
    if lines:
        for line in db.scalars(
            select(RecipeIngredient).where(RecipeIngredient.recipe_version_id == source.id)
        ):
            db.add(
                RecipeIngredient(
                    recipe_version_id=target.id,
                    **{name: getattr(line, name) for name in _LINE_FIELDS},
                )
            )
    for step in db.scalars(
        select(RecipeProcessStep).where(RecipeProcessStep.recipe_version_id == source.id)
    ):
        db.add(
            RecipeProcessStep(
                recipe_version_id=target.id,
                step_type=step.step_type,
                sequence=step.sequence,
                name=step.name,
                duration_minutes=step.duration_minutes,
                temperature_c=step.temperature_c,
                details=dict(step.details or {}),
            )
        )
    water = db.scalar(
        select(WaterProfileTarget).where(WaterProfileTarget.recipe_version_id == source.id)
    )
    if water is not None:
        db.add(
            WaterProfileTarget(
                recipe_version_id=target.id,
                calcium_ppm=water.calcium_ppm,
                magnesium_ppm=water.magnesium_ppm,
                sodium_ppm=water.sodium_ppm,
                chloride_ppm=water.chloride_ppm,
                sulfate_ppm=water.sulfate_ppm,
                bicarbonate_ppm=water.bicarbonate_ppm,
            )
        )

    copy_detail(db, source.id, target.id)


def _new_version_row(source: RecipeVersion, recipe_id: uuid.UUID, number: int) -> RecipeVersion:
    version = RecipeVersion(
        recipe_id=recipe_id,
        version_number=number,
        **{name: getattr(source, name) for name in _VERSION_FIELDS},
    )
    # A copy is our own recipe now: keep where it came from, but not the import key,
    # so a BeerSmith re-import never adds versions to the copy.
    if source.source_record:
        version.source_record = {
            k: v for k, v in source.source_record.items() if k not in ("source_id", "fingerprint")
        } | {"copied_from_version_id": str(source.id)}
    return version


def list_versions(db: Session, user: User, recipe_id: uuid.UUID) -> list[dict]:
    _owned_recipe(db, user, recipe_id)
    versions = list(
        db.scalars(
            select(RecipeVersion)
            .where(RecipeVersion.recipe_id == recipe_id)
            .order_by(RecipeVersion.version_number.desc())
        )
    )
    brewed = _brewed_counts(db, [v.id for v in versions])
    return [
        {
            "version_id": v.id,
            "version_number": v.version_number,
            "created_at": v.created_at,
            "change_note": v.change_note,
            "brewed": brewed[v.id] > 0,
        }
        for v in versions
    ]


def copy_version(db: Session, user: User, version_id: uuid.UUID, name: str | None) -> RecipeVersion:
    source = get_owned_version(db, user, version_id)
    original = db.get(Recipe, source.recipe_id)
    recipe = Recipe(owner_id=user.id, name=(name or f"{original.name} (copy)").strip()[:160])
    db.add(recipe)
    db.flush()
    version = _new_version_row(source, recipe.id, 1)
    version.change_note = f"Copied from {original.name} v{source.version_number}"
    db.add(version)
    db.flush()
    _copy_children(db, source, version, lines=True)
    audit(db, user.id, "RECIPE_COPIED", "Recipe", recipe.id, {"from_version": str(source.id)})
    db.commit()
    db.refresh(version)
    return version


def _recalculate(db: Session, user: User, version: RecipeVersion, lines: list[RecipeIngredient]):
    """Our own numbers for the edited version, with the same assumptions as before.
    Left empty when the recipe has no equipment profile or batch size."""
    if not version.equipment_profile_id or not version.batch_size_liters:
        version.calculation_inputs = None
        version.calculation_outputs = None
        return
    equipment = db.get(EquipmentProfile, version.equipment_profile_id)
    inputs = version.calculation_inputs or {}

    def assumed(key: str, default: Decimal) -> Decimal:
        return Decimal(str(inputs[key])) if inputs.get(key) is not None else default

    resolved = [(line, db.get(Ingredient, line.ingredient_id), None) for line in lines]
    try:
        new_inputs, outputs = _calculate(
            resolved,
            equipment,
            version.batch_size_liters,
            version.boil_duration_minutes if version.boil_duration_minutes is not None else 60,
            version.apparent_attenuation or DEFAULT_ATTENUATION,
            assumed("mash_ratio_liters_per_kg", DEFAULT_MASH_RATIO),
            assumed("grain_temperature_c", DEFAULT_GRAIN_C),
            assumed("mash_temperature_c", DEFAULT_MASH_C),
            version.target_carbonation_volumes or DEFAULT_CARBONATION,
        )
    except (KeyError, ValueError, ArithmeticError) as error:
        raise DomainError(f"Could not calculate the new version: {error}") from error
    version.calculation_inputs = new_inputs
    version.calculation_outputs = outputs
    version.equipment_snapshot = _equipment_snapshot(equipment)


def save_new_version(db: Session, user: User, version_id: uuid.UUID, command) -> RecipeVersion:
    """Edit = a new version built from ``version_id`` with the changes applied.
    The source version is never changed. With ``new_recipe_name`` the result is version 1
    of a separate recipe, and the source recipe stays as it is."""
    source = get_owned_version(db, user, version_id)
    recipe = db.get(Recipe, source.recipe_id)
    new_name = (command.new_recipe_name or "").strip()
    if new_name:
        recipe = Recipe(owner_id=user.id, name=new_name)
        db.add(recipe)
        db.flush()
    latest = db.scalar(
        select(func.max(RecipeVersion.version_number)).where(RecipeVersion.recipe_id == recipe.id)
    )
    version = _new_version_row(source, recipe.id, (latest or 0) + 1)
    if not new_name:
        version.source_record = source.source_record  # same recipe: keep its import link
    version.change_note = command.change_note.strip()
    if not new_name and command.name and command.name.strip() != recipe.name:
        recipe.name = command.name.strip()[:160]
    for field in ("style_name", "batch_size_liters", "boil_duration_minutes", "notes"):
        if field in command.model_fields_set:
            setattr(version, field, getattr(command, field))
    if "target_og" in command.model_fields_set:
        version.target_og = command.target_og
    if getattr(command, "apparent_attenuation", None) is not None:
        version.apparent_attenuation = command.apparent_attenuation
    db.add(version)
    db.flush()
    lines: list[RecipeIngredient] = []
    for line in command.ingredients:
        _ingredient_and_unit(db, user, line.ingredient_id, line.unit)
        row = RecipeIngredient(
            recipe_version_id=version.id,
            ingredient_id=line.ingredient_id,
            ingredient_lot_id=line.ingredient_lot_id,
            amount=line.amount,
            unit=line.unit,
            use_stage=line.use_stage,
            timing_minutes=line.timing_minutes,
            percentage=line.percentage,
            hop_alpha_acid_percent=line.hop_alpha_acid_percent,
            whirlpool_temperature_c=line.whirlpool_temperature_c,
            notes=line.notes,
        )
        db.add(row)
        lines.append(row)
    db.flush()
    _copy_children(db, source, version, lines=False)
    db.flush()
    apply_process(db, user, version, command)
    _recalculate(db, user, version, lines)
    if getattr(command, "diagnosis_id", None):
        mark_accepted(db, user, command.diagnosis_id, source.id, version.id)
    audit(
        db,
        user.id,
        "RECIPE_VERSION_CREATED",
        "RecipeVersion",
        version.id,
        {"version_number": version.version_number, "from_version": str(source.id)},
    )
    db.commit()
    db.refresh(version)
    return version


def delete_recipe(db: Session, user: User, recipe_id: uuid.UUID) -> None:
    recipe = _owned_recipe(db, user, recipe_id)
    version_ids = list(
        db.scalars(select(RecipeVersion.id).where(RecipeVersion.recipe_id == recipe.id))
    )
    used = sum(_brewed_counts(db, version_ids).values())
    if used:
        raise ConflictError(
            f"{recipe.name} has been brewed ({used} batch or brew record"
            f"{'s' if used != 1 else ''}), so it is kept for your history. "
            "Copy it or save a new version instead.",
            code="RECIPE_BREWED",
        )
    audit(db, user.id, "RECIPE_DELETED", "Recipe", recipe.id, {"name": recipe.name})
    for version_id in version_ids:
        _delete_version_rows(db, version_id)
    db.delete(recipe)
    db.commit()


def delete_version(db: Session, user: User, version_id: uuid.UUID) -> uuid.UUID:
    """Delete one never-brewed version; the recipe keeps its other versions.
    Returns the version to show next (the newest one left)."""
    version = get_owned_version(db, user, version_id)
    if _brewed_counts(db, [version.id])[version.id]:
        raise ConflictError("This version has been brewed, so it is kept.", code="VERSION_BREWED")
    remaining = list(
        db.scalars(
            select(RecipeVersion)
            .where(RecipeVersion.recipe_id == version.recipe_id, RecipeVersion.id != version.id)
            .order_by(RecipeVersion.version_number.desc())
        )
    )
    if not remaining:
        raise ConflictError(
            "This is the only version. Delete the whole recipe instead.", code="LAST_VERSION"
        )
    audit(
        db,
        user.id,
        "RECIPE_VERSION_DELETED",
        "RecipeVersion",
        version.id,
        {"version_number": version.version_number},
    )
    _delete_version_rows(db, version.id)
    db.commit()
    return remaining[0].id


def _delete_version_rows(db: Session, version_id: uuid.UUID) -> None:
    # Children are removed explicitly so this works the same on SQLite and Postgres.
    for model in (RecipeIngredient, RecipeProcessStep, WaterProfileTarget, RecipeProcessDetail):
        for row in db.scalars(select(model).where(model.recipe_version_id == version_id)):
            db.delete(row)
    for model in (AiReview, SensoryTarget):
        for row in db.scalars(select(model).where(model.recipe_version_id == version_id)):
            db.delete(row)
    db.flush()
    db.delete(db.get(RecipeVersion, version_id))
    db.flush()
