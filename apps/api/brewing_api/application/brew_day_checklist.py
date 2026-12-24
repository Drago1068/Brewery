"""Brew-day checklist for a Lab batch, built from its recipe version.

The steps are derived from the recipe each time (never stored), so they always
match the version being brewed. What the brewer does on the day is kept on the
batch as one small JSON record: which steps are done, when each timer started
(and was paused), timers the brewer added, the readings taken and notes. OG, FG
and fermenter volume are also written to the batch columns so planned vs actual
picks them up.
"""

from __future__ import annotations

import copy
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.errors import DomainError
from brewing_api.application.events import audit
from brewing_api.application.lab import _owned_batch
from brewing_api.application.planned_vs_actual import planned_vs_actual
from brewing_api.application.split_brew import (
    in_fermenter,
    share_brew_day,
    share_of,
    split_view,
)
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.recipes.models import (
    Recipe,
    RecipeIngredient,
    RecipeProcessStep,
    RecipeVersion,
)
from brewing_api.platform.time import utc_now

# Readings the brewer can type in, with the range that makes sense for each.
# Gravities are specific gravity and volumes liters; the phone converts.
ENTRIES = {
    "strike_temperature_c": (Decimal("30"), Decimal("100")),
    "mash_temperature_c": (Decimal("30"), Decimal("85")),
    "mash_ph": (Decimal("4.0"), Decimal("7.0")),
    "mash_gravity": (Decimal("0.990"), Decimal("1.200")),
    "preboil_volume_liters": (Decimal("0.5"), Decimal("4000")),
    "preboil_gravity": (Decimal("0.990"), Decimal("1.200")),
    "postboil_volume_liters": (Decimal("0.5"), Decimal("4000")),
    "og": (Decimal("0.990"), Decimal("1.200")),
    "fg": (Decimal("0.980"), Decimal("1.200")),
    "fermenter_volume_liters": (Decimal("0.5"), Decimal("4000")),
    "pitch_temperature_c": (Decimal("0"), Decimal("40")),
}
# Entries that are also batch columns (read by planned vs actual and the batch page).
BATCH_COLUMNS = {
    "og": "og",
    "fg": "fg",
    "fermenter_volume_liters": "fermenter_volume_liters",
}
# Keyed parts of the record; each key is set or cleared on its own.
SECTIONS = ("done", "timers", "paused", "entries", "readings", "extra", "notes")
MAX_KEYS = 300
MASH_OUT_C = Decimal("75.6")  # 168 F


def _s(value) -> str | None:
    return None if value is None else str(value)


def _item(line: RecipeIngredient, ingredient: Ingredient | None, share: Decimal) -> dict:
    # A split wort: each fermenter gets its share of what goes in after the boil.
    amount = line.amount * share if share != 1 and in_fermenter(line.use_stage) else line.amount
    return {
        "name": ingredient.name if ingredient else "Ingredient",
        "category": ingredient.category if ingredient else None,
        "amount": str(amount),
        "unit": line.unit,
        "use_stage": line.use_stage,
        "minutes": line.timing_minutes,
        "whirlpool_temperature_c": _s(line.whirlpool_temperature_c),
    }


def _is_mash_out(name: str, temperature) -> bool:
    squeezed = name.lower().replace(" ", "").replace("-", "")
    return "mashout" in squeezed or (temperature is not None and temperature >= 74)


def main_rest_key(steps: list[dict]) -> str:
    """The rest that makes the sugar: the longest one at saccharification
    temperature. Its average is the batch's mash temperature."""
    rests = [s for s in steps if s["key"].startswith("mash-rest-")]
    converting = [
        s for s in rests if s.get("temperature_c") and 60 <= Decimal(s["temperature_c"]) < 74
    ]
    if not converting:
        return "mash-rest-0"
    return max(converting, key=lambda s: s.get("timer_minutes") or 0)["key"]


def build_steps(
    version: RecipeVersion,
    process_steps: list[RecipeProcessStep],
    lines: list[tuple[RecipeIngredient, Ingredient | None]],
    share: Decimal = Decimal(1),
) -> list[dict]:
    """Ordered checklist: prep, mash, lauter, boil (additions by time), whirlpool,
    chill and pitch, then what comes later (dry hops)."""
    outputs = version.calculation_outputs or {}
    boil = version.boil_duration_minutes or 60
    by_stage: dict[str, list[dict]] = {}
    for line, ingredient in lines:
        by_stage.setdefault(line.use_stage, []).append(_item(line, ingredient, share))

    steps: list[dict] = []

    def add(key: str, phase: str, title: str, **extra) -> None:
        steps.append({"key": key, "phase": phase, "title": title, **extra})

    mash_items = by_stage.get("MASH", [])
    salts = [i for i in mash_items if i["category"] == "WATER_ADDITION"]
    add(
        "strike-water",
        "prep",
        "Heat strike water",
        volume_liters=outputs.get("strike_liters"),
        temperature_c=outputs.get("strike_temperature_c"),
        items=salts,
        measure=["strike_temperature_c"],
    )
    grains = [i for i in mash_items if i["category"] != "WATER_ADDITION"]
    add("mash-in", "mash", "Mash in", items=grains)

    mash_steps = [s for s in process_steps if s.step_type == "MASH"]
    if not mash_steps:
        target = version.target_mash_temperature
        if target is not None and version.mash_temperature_unit == "degF":
            target = (target - 32) * 5 / 9
        add(
            "mash-rest-0",
            "mash",
            "Mash rest",
            timer_minutes=version.planned_mash_duration_minutes,
            temperature_c=_s(target),
            measure=["mash_ph", "mash_gravity"],
        )
    for index, step in enumerate(mash_steps):
        add(
            f"mash-rest-{index}",
            "mash",
            step.name,
            timer_minutes=step.duration_minutes,
            temperature_c=_s(step.temperature_c),
            measure=["mash_ph", "mash_gravity"] if index == 0 else [],
        )
    if not any(_is_mash_out(step.name, step.temperature_c) for step in mash_steps):
        add(
            "mash-out",
            "mash",
            "Mash out",
            timer_minutes=10,
            temperature_c=str(MASH_OUT_C),
            optional=True,
        )

    add(
        "lauter",
        "mash",
        "Sparge and collect wort",
        volume_liters=outputs.get("sparge_liters"),
        planned_volume_liters=outputs.get("pre_boil_liters"),
        items=by_stage.get("FIRST_WORT", []),
        measure=["preboil_volume_liters", "preboil_gravity"],
    )

    add("boil-start", "boil", "Start the boil", timer_minutes=boil, is_boil=True)
    # Longest first; additions with no time in the recipe (BeerSmith keeps none
    # for misc items such as finings) go last, for the brewer to place.
    boil_items = sorted(
        by_stage.get("BOIL", []),
        key=lambda i: (i["minutes"] is None, -min(i["minutes"] or 0, boil)),
    )
    for index, item in enumerate(boil_items):
        add(
            f"boil-add-{index}",
            "boil",
            f"Add {item['name']}",
            items=[item],
            boil_minute=None if item["minutes"] is None else min(item["minutes"], boil),
        )

    whirlpool = by_stage.get("WHIRLPOOL", [])
    add(
        "flameout",
        "chill",
        "Flameout" + (" and whirlpool" if whirlpool else ""),
        items=whirlpool,
        timer_minutes=max((i["minutes"] or 0 for i in whirlpool), default=0) or None,
        measure=["postboil_volume_liters"],
    )
    add(
        "chill",
        "chill",
        "Chill and transfer to the fermenter",
        planned_volume_liters=_fermenter_liters(version, share),
        measure=["og", "fermenter_volume_liters"],
    )
    add(
        "pitch",
        "chill",
        "Oxygenate and pitch yeast",
        items=by_stage.get("FERMENTATION", []),
        measure=["pitch_temperature_c"],
    )
    later = by_stage.get("DRY_HOP", []) + by_stage.get("PACKAGING", [])
    if later:
        add("later", "later", "Later in fermentation", items=later)
    return steps


def _fermenter_liters(version: RecipeVersion, share: Decimal) -> str | None:
    whole = (version.calculation_outputs or {}).get("batch_liters") or version.batch_size_liters
    if whole is None or share == 1:
        return _s(whole)
    return str(Decimal(str(whole)) * share)


def _planned(version: RecipeVersion, share: Decimal) -> dict:
    outputs = version.calculation_outputs or {}
    return {
        "strike_liters": outputs.get("strike_liters"),
        "strike_temperature_c": outputs.get("strike_temperature_c"),
        "preboil_volume_liters": outputs.get("pre_boil_liters"),
        "postboil_volume_liters": outputs.get("post_boil_liters"),
        "fermenter_volume_liters": _fermenter_liters(version, share),
        "mash_ph": _s(version.target_mash_ph),
        "boil_minutes": version.boil_duration_minutes or 60,
    }


def _progress(batch) -> dict:
    record = copy.deepcopy(batch.brew_day or {})
    for key in SECTIONS:
        record.setdefault(key, {})
    # OG, FG and volume can also be typed on the batch page; the columns win.
    for key, column in BATCH_COLUMNS.items():
        value = getattr(batch, column)
        if value is None:
            record["entries"].pop(key, None)
        else:
            record["entries"][key] = str(value)
    return record


def _steps(db: Session, batch) -> list[dict]:
    version = db.get(RecipeVersion, batch.recipe_version_id)
    process_steps = list(
        db.scalars(
            select(RecipeProcessStep)
            .where(RecipeProcessStep.recipe_version_id == version.id)
            .order_by(RecipeProcessStep.sequence)
        )
    )
    lines = list(
        db.execute(
            select(RecipeIngredient, Ingredient)
            .outerjoin(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
            .where(RecipeIngredient.recipe_version_id == version.id)
            .order_by(RecipeIngredient.amount.desc())
        ).tuples()
    )
    return build_steps(version, process_steps, lines, share_of(batch))


def checklist(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    batch = _owned_batch(db, user, batch_id)
    version = db.get(RecipeVersion, batch.recipe_version_id)
    recipe = db.get(Recipe, version.recipe_id)
    return {
        "batch_id": batch.id,
        "recipe_version_id": version.id,
        "label": batch.label,
        "recipe_name": recipe.name,
        "version_number": version.version_number,
        "steps": _steps(db, batch),
        "planned": _planned(version, share_of(batch)),
        "split": split_view(db, batch),
        "progress": _progress(batch),
        "planned_vs_actual": planned_vs_actual(version, batch),
    }


def _entry(batch, key: str, value: Decimal | None) -> str | None:
    if key not in ENTRIES:
        raise DomainError(f"Unknown reading: {key}", 422)
    if value is not None:
        low, high = ENTRIES[key]
        if not low <= value <= high:
            raise DomainError(f"{key} should be between {low} and {high}", 422)
    if key in BATCH_COLUMNS:
        setattr(batch, BATCH_COLUMNS[key], value)
    return None if value is None else str(value)


def _mash_average(record: dict, rest_key: str) -> None:
    """The mash temperature the rest of the app uses is the average of the
    readings taken during the main rest."""
    taken = [
        Decimal(r["temperature_c"]) for r in record["readings"].values() if r["step"] == rest_key
    ]
    if taken:
        average = (sum(taken) / len(taken)).quantize(Decimal("0.01"))
        record["entries"]["mash_temperature_c"] = str(average)
    else:
        record["entries"].pop("mash_temperature_c", None)


def update(db: Session, user: User, batch_id: uuid.UUID, command) -> dict:
    """Merge a change into the brew-day record. A null value clears that key, so
    unticking a step or stopping a timer is the same call."""
    batch = _owned_batch(db, user, batch_id)
    record = _progress(batch)
    for section in SECTIONS:
        for key, value in (getattr(command, section) or {}).items():
            if section == "entries":
                value = _entry(batch, key, value)
            elif isinstance(value, datetime):
                value = value.isoformat()
            elif value is not None:
                value = value.model_dump(mode="json")
            if value is None:
                record[section].pop(key, None)
            else:
                record[section][key] = value
        if len(record[section]) > MAX_KEYS:
            raise DomainError(f"Too many {section} on this brew day", 422)
    # A stopped timer can't be paused, and a removed timer can't be running.
    for key in command.extra:
        if key not in record["extra"]:
            record["timers"].pop(key, None)
            record["done"].pop(key, None)
    record["paused"] = {k: v for k, v in record["paused"].items() if k in record["timers"]}
    if command.readings:
        _mash_average(record, main_rest_key(_steps(db, batch)))
    if batch.brew_date is None and record["done"]:
        # The phone sends its local date: brewing runs past midnight UTC in the US.
        batch.brew_date = command.today or utc_now().date()
    batch.brew_day = record
    share_brew_day(db, batch)
    audit(db, user.id, "BREW_DAY_UPDATED", "LabBatch", batch.id)
    db.commit()
    return checklist(db, user, batch_id)


GRAMS_PER_OZ = Decimal("28.349523125")
GRAMS_PER_LB = Decimal("453.59237")


def _amount(item: dict) -> str:
    value = Decimal(item["amount"])
    # Salts and acids are weighed and measured small.
    if item["unit"] == "g" and item.get("category") == "WATER_ADDITION":
        return f"{value:.1f} g"
    if item["unit"] == "L" and value < Decimal("0.5"):
        return f"{value * 1000:.0f} mL"
    if item["unit"] == "g":
        if value >= GRAMS_PER_LB:
            return f"{value / GRAMS_PER_LB:.2f} lb"
        return f"{value / GRAMS_PER_OZ:.2f} oz"
    if item["unit"] == "L":
        return f"{value / Decimal('3.785411784'):.2f} gal"
    return f"{value.normalize()}"


def _ics_text(text: str) -> str:
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def alarm_events(
    steps: list[dict], progress: dict, now: datetime
) -> list[tuple[str, datetime, str]]:
    """(uid key, when, title) for every alarm still ahead: running timers ending,
    and boil additions coming due once the boil timer has started."""
    paused = progress.get("paused", {})
    # A paused timer has no end time until it is resumed.
    timers = {k: v for k, v in progress.get("timers", {}).items() if k not in paused}
    done = progress.get("done", {})
    extra = [
        {"key": key, "phase": "extra", "title": timer["name"], "timer_minutes": timer["minutes"]}
        for key, timer in progress.get("extra", {}).items()
    ]
    steps = [*steps, *extra]
    events = []
    boil = next((s for s in steps if s.get("is_boil")), None)
    for step in steps:
        start = timers.get(step["key"])
        if step.get("timer_minutes") and start and step["key"] not in done:
            when = datetime.fromisoformat(start) + timedelta(minutes=step["timer_minutes"])
            title = "Boil done: flameout" if step.get("is_boil") else f"{step['title']} done"
            events.append((step["key"], when, title))
    boil_start = timers.get(boil["key"]) if boil else None
    if boil_start and boil.get("timer_minutes"):
        for step in steps:
            minute = step.get("boil_minute")
            if step["phase"] != "boil" or minute is None or step["key"] in done:
                continue
            when = datetime.fromisoformat(boil_start) + timedelta(
                minutes=boil["timer_minutes"] - minute
            )
            item = (step.get("items") or [{}])[0]
            what = f"{_amount(item)} {item['name']}" if item.get("amount") else step["title"]
            events.append((step["key"], when, f"Add {what}"))
    return sorted((e for e in events if e[1] > now), key=lambda e: e[1])


def alarms_ics(db: Session, user: User, batch_id: uuid.UUID) -> str:
    """Calendar file with an alert at each coming addition and timer end. A phone
    calendar sounds these when locked, which a web page cannot do on its own."""
    data = checklist(db, user, batch_id)
    stamp = utc_now().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Brewing Platform//Brew day//EN"]
    for key, when, title in alarm_events(data["steps"], data["progress"], utc_now()):
        at = when.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        end = (when + timedelta(minutes=1)).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        summary = _ics_text(f"{title} ({data['label']})")
        lines += [
            "BEGIN:VEVENT",
            f"UID:{batch_id}-{key}-{at}@brewing",
            f"DTSTAMP:{stamp}",
            f"DTSTART:{at}",
            f"DTEND:{end}",
            f"SUMMARY:{summary}",
            "BEGIN:VALARM",
            "ACTION:DISPLAY",
            f"DESCRIPTION:{summary}",
            "TRIGGER:PT0S",
            "END:VALARM",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
