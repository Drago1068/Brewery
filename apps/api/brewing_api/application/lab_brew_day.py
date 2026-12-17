"""Brew-day checklist for a Lab batch.

The steps are built from the recipe version every time (mash, boil additions by
minutes left, whirlpool, chill, pitch), so nothing about the recipe is copied.
Only progress is stored on the batch: when a step was started or done, and the
readings taken. Readings for OG and volume into the fermenter go straight onto
the batch, so planned vs actual picks them up.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from brewing_api.application.errors import DomainError, NotFoundError
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.lab.models import LabBatch
from brewing_api.domain.recipes.models import RecipeIngredient, RecipeProcessStep, RecipeVersion
from brewing_api.platform.time import utc_now

GRAMS_PER_OUNCE = Decimal("28.349523125")
GRAMS_PER_POUND = Decimal("453.59237")
LITERS_PER_GALLON = Decimal("3.785411784")

# Readings: key -> (label, unit the API takes, lowest, highest).
READINGS = {
    "mash_temperature_c": ("Mash temperature", "C", Decimal("30"), Decimal("90")),
    "mash_ph": ("Mash pH", "pH", Decimal("4.0"), Decimal("7.0")),
    "pre_boil_volume_liters": ("Pre-boil volume", "L", Decimal("0.5"), Decimal("2000")),
    "pre_boil_gravity": ("Pre-boil gravity", "SG", Decimal("1.000"), Decimal("1.200")),
    "og": ("Original gravity", "SG", Decimal("1.000"), Decimal("1.200")),
    "fermenter_volume_liters": ("Volume into fermenter", "L", Decimal("0.5"), Decimal("2000")),
}
# Readings that also live on the batch itself.
BATCH_FIELDS = {"og": "og", "fermenter_volume_liters": "fermenter_volume_liters"}


@dataclass
class Step:
    key: str
    section: str
    title: str
    detail: str = ""
    minutes: int | None = None  # a timer, when the step is a hold
    at_minutes_left: int | None = None  # boil additions: when to add, counted down
    reading: str | None = None
    planned: str | None = None
    items: list[str] = field(default_factory=list)


def _dec(value) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _f(celsius) -> str:
    return f"{(Decimal(str(celsius)) * 9 / 5 + 32):.0f}°F"


def _gal(liters) -> str:
    return f"{(Decimal(str(liters)) / LITERS_PER_GALLON):.1f} gal"


def _trim(value: Decimal, places: int) -> str:
    text = f"{value:.{places}f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def amount_text(amount: Decimal, unit: str, category: str | None) -> str:
    unit = (unit or "").lower()
    if unit == "g":
        if category == "FERMENTABLE" and amount >= GRAMS_PER_POUND / 2:
            return f"{_trim(amount / GRAMS_PER_POUND, 2)} lb"
        if amount < 10 and category not in ("HOP", "FERMENTABLE"):
            return f"{_trim(amount, 1)} g"
        return f"{_trim(amount / GRAMS_PER_OUNCE, 2)} oz"
    if unit == "kg":
        return f"{_trim(amount * 1000 / GRAMS_PER_POUND, 2)} lb"
    if unit == "each":
        return f"{_trim(amount, 1)} pkg"
    return f"{_trim(amount, 2)} {unit}"


def _line(item: RecipeIngredient, ingredient: Ingredient | None) -> str:
    name = ingredient.name if ingredient else "Ingredient"
    category = ingredient.category if ingredient else None
    return f"{amount_text(item.amount, item.unit, category)} {name}"


def build_steps(db: Session, version: RecipeVersion) -> list[Step]:
    outputs = version.calculation_outputs or {}
    process = list(
        db.scalars(
            select(RecipeProcessStep)
            .where(RecipeProcessStep.recipe_version_id == version.id)
            .order_by(RecipeProcessStep.sequence, RecipeProcessStep.id)
        )
    )
    lines = list(
        db.scalars(
            select(RecipeIngredient)
            .where(RecipeIngredient.recipe_version_id == version.id)
            .order_by(RecipeIngredient.id)
        )
    )
    ingredients = {
        i.id: i
        for i in db.scalars(
            select(Ingredient).where(Ingredient.id.in_({line.ingredient_id for line in lines}))
        )
    }

    def by_stage(*stages: str) -> list[RecipeIngredient]:
        return [line for line in lines if line.use_stage in stages]

    def category(line: RecipeIngredient) -> str | None:
        ingredient = ingredients.get(line.ingredient_id)
        return ingredient.category if ingredient else None

    def text(line: RecipeIngredient) -> str:
        return _line(line, ingredients.get(line.ingredient_id))

    steps: list[Step] = []

    # Mash
    strike_l, strike_c = (
        _dec(outputs.get("strike_liters")),
        _dec(outputs.get("strike_temperature_c")),
    )
    strike = "Heat the strike water"
    if strike_l and strike_c:
        strike = f"Heat {_gal(strike_l)} of strike water to {_f(strike_c)}"
    steps.append(Step("strike", "Mash", strike))
    mash_lines = sorted(by_stage("MASH"), key=lambda line: -line.amount)
    grains = [text(x) for x in mash_lines if category(x) == "FERMENTABLE"]
    others = [text(x) for x in mash_lines if category(x) != "FERMENTABLE"]
    steps.append(
        Step(
            "mash-in",
            "Mash",
            "Mash in",
            "Add the grain, then the salts and acid.",
            items=grains + others,
        )
    )
    mash_steps = [s for s in process if s.step_type == "MASH"]
    target = version.target_mash_temperature
    planned_mash_c = None
    if target is not None:
        degf = (version.mash_temperature_unit or "").lower() == "degf"
        planned_mash_c = str((target - 32) * 5 / 9 if degf else target)
    elif mash_steps and mash_steps[0].temperature_c is not None:
        planned_mash_c = str(mash_steps[0].temperature_c)
    checks = [
        Step(
            "mash-temp",
            "Mash",
            "Check the mash temperature",
            reading="mash_temperature_c",
            planned=planned_mash_c,
        ),
        Step(
            "mash-ph",
            "Mash",
            "Check the mash pH (after 10 to 15 minutes)",
            reading="mash_ph",
            planned=None if version.target_mash_ph is None else str(version.target_mash_ph),
        ),
    ]
    if not mash_steps:
        steps.extend(checks)
    for index, step in enumerate(mash_steps):
        hold = f"{step.name or 'Rest'}"
        if step.temperature_c is not None:
            hold += f" at {_f(step.temperature_c)}"
        steps.append(Step(f"mash-{index}", "Mash", hold, minutes=step.duration_minutes or None))
        if index == 0:
            steps.extend(checks)
    sparge = _dec(outputs.get("sparge_liters"))
    if sparge and sparge > 0:
        steps.append(Step("sparge", "Mash", f"Sparge with {_gal(sparge)}"))

    # Boil
    first_wort = by_stage("FIRST_WORT")
    if first_wort:
        steps.append(
            Step(
                "first-wort",
                "Boil",
                "First wort hops: add while running off",
                items=[text(x) for x in first_wort],
            )
        )
    pre_boil = _dec(outputs.get("pre_boil_liters"))
    post_boil = _dec(outputs.get("post_boil_liters"))
    og = _dec(outputs.get("og"))
    steps.append(
        Step(
            "pre-boil-volume",
            "Boil",
            "Measure the pre-boil volume",
            reading="pre_boil_volume_liters",
            planned=None if pre_boil is None else str(pre_boil),
        )
    )
    planned_pre_gravity = None
    if og and pre_boil and post_boil and og > 1:
        planned_pre_gravity = str(1 + (og - 1) * post_boil / pre_boil)
    steps.append(
        Step(
            "pre-boil-gravity",
            "Boil",
            "Measure the pre-boil gravity",
            reading="pre_boil_gravity",
            planned=planned_pre_gravity,
        )
    )
    boil_minutes = version.boil_duration_minutes or 60
    steps.append(Step("boil", "Boil", f"Boil for {boil_minutes} min", minutes=boil_minutes))
    boil_lines = by_stage("BOIL")
    for minutes_left in sorted({x.timing_minutes or 0 for x in boil_lines}, reverse=True):
        group = [text(x) for x in boil_lines if (x.timing_minutes or 0) == minutes_left]
        title = "At flameout" if minutes_left == 0 else f"{minutes_left} min left"
        steps.append(
            Step(
                f"boil-{minutes_left}",
                "Boil",
                title,
                items=group,
                at_minutes_left=min(minutes_left, boil_minutes),
            )
        )

    # Whirlpool
    whirlpool = by_stage("WHIRLPOOL")
    by_temp: dict[Decimal | None, list[RecipeIngredient]] = {}
    for line in whirlpool:
        by_temp.setdefault(line.whirlpool_temperature_c, []).append(line)
    # Hottest first. Within one temperature the longest steep goes in first; a
    # shorter one goes in when that many minutes are left.
    for index, temp in enumerate(sorted(by_temp, key=lambda t: -(t if t is not None else 999))):
        group = sorted(by_temp[temp], key=lambda line: -(line.timing_minutes or 0))
        hold = group[0].timing_minutes or None
        items = []
        for line in group:
            minutes = line.timing_minutes or 0
            later = hold and minutes < hold
            items.append(text(line) + (f" with {minutes} min left" if later else ""))
        title = "Whirlpool" if temp is None else f"Cool to {_f(temp)} and whirlpool"
        steps.append(Step(f"whirlpool-{index}", "Whirlpool", title, items=items, minutes=hold))

    # Into the fermenter
    steps.append(Step("chill", "Fermenter", "Chill to pitching temperature"))
    steps.append(
        Step(
            "og",
            "Fermenter",
            "Measure the OG",
            reading="og",
            planned=None if og is None else str(og),
        )
    )
    batch_l = _dec(outputs.get("batch_liters")) or version.batch_size_liters
    steps.append(
        Step(
            "volume",
            "Fermenter",
            "Measure the volume in the fermenter",
            reading="fermenter_volume_liters",
            planned=None if batch_l is None else str(batch_l),
        )
    )
    pitch = by_stage("FERMENTATION")
    steps.append(Step("pitch", "Fermenter", "Pitch the yeast", items=[text(x) for x in pitch]))
    dry = by_stage("DRY_HOP")
    if dry:
        items = []
        for x in sorted(dry, key=lambda line: line.timing_minutes or 0):
            days = Decimal(x.timing_minutes or 0) / 1440
            items.append(text(x) + (f" for {_trim(days, 1)} days" if days else ""))
        steps.append(Step("dry-hop", "Later", "Dry hops (during fermentation)", items=items))
    return steps


def _owned(db: Session, user: User, batch_id: uuid.UUID) -> LabBatch:
    batch = db.scalar(select(LabBatch).where(LabBatch.id == batch_id, LabBatch.owner_id == user.id))
    if batch is None:
        raise NotFoundError("Batch not found")
    return batch


def _state(batch: LabBatch) -> dict:
    state = dict(batch.brew_day or {})
    state.setdefault("steps", {})
    state.setdefault("readings", {})
    for key, column in BATCH_FIELDS.items():
        value = getattr(batch, column)
        if value is not None:
            state["readings"][key] = str(value)
    return state


def checklist(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    batch = _owned(db, user, batch_id)
    version = db.get(RecipeVersion, batch.recipe_version_id)
    state = _state(batch)
    out = []
    for step in build_steps(db, version):
        progress = state["steps"].get(step.key, {})
        reading = None
        if step.reading:
            label, unit, _low, _high = READINGS[step.reading]
            reading = {
                "key": step.reading,
                "label": label,
                "unit": unit,
                "planned": step.planned,
                "value": state["readings"].get(step.reading),
            }
        out.append(
            {
                "key": step.key,
                "section": step.section,
                "title": step.title,
                "detail": step.detail,
                "items": step.items,
                "minutes": step.minutes,
                "at_minutes_left": step.at_minutes_left,
                "reading": reading,
                "started_at": progress.get("started_at"),
                "done_at": progress.get("done_at"),
            }
        )
    return {"batch_id": str(batch.id), "label": batch.label, "steps": out}


def update_step(
    db: Session, user: User, batch_id: uuid.UUID, key: str, action: str, value: str | None
) -> dict:
    batch = _owned(db, user, batch_id)
    version = db.get(RecipeVersion, batch.recipe_version_id)
    step = next((s for s in build_steps(db, version) if s.key == key), None)
    if step is None:
        raise DomainError("That step is not on this batch's checklist")
    state = dict(batch.brew_day or {})
    steps = dict(state.get("steps") or {})
    readings = dict(state.get("readings") or {})
    progress = dict(steps.get(key) or {})
    now = utc_now().isoformat()

    if action == "start":
        progress["started_at"] = now
        progress.pop("done_at", None)
    elif action == "done":
        progress["done_at"] = now
    elif action == "undo":
        progress = {}
    elif action == "record":
        if not step.reading:
            raise DomainError("This step has no reading")
        _label, unit, low, high = READINGS[step.reading]
        number = _dec(value)
        if number is None:
            raise DomainError("Enter a number")
        if not low <= number <= high:
            raise DomainError(f"That reading is outside {low} to {high} {unit}")
        readings[step.reading] = str(number)
        if step.reading in BATCH_FIELDS:
            setattr(batch, BATCH_FIELDS[step.reading], number)
        progress["done_at"] = now
    else:
        raise DomainError("Unknown action")

    if batch.brew_date is None and action in ("start", "done", "record"):
        batch.brew_date = utc_now().date()
    steps[key] = progress
    batch.brew_day = {"steps": steps, "readings": readings}
    flag_modified(batch, "brew_day")
    db.commit()
    return checklist(db, user, batch_id)


def brew_day_readings(batch: LabBatch) -> dict:
    return dict((batch.brew_day or {}).get("readings") or {})
