"""AI batch diagnosis: why a finished batch came out the way it did, and a drafted
next version of the recipe.

The model sees the plan (recipe, process, taste target), what was measured (planned
vs actual, brew-day readings, the Tilt log) and how the beer tasted (tastings, the
brewer's rating and review). It answers with findings and at most five changes.

The changes are a draft only. They are resolved here against the version (which
ingredient line, which step, stored units) and checked for sane values, so the
recipe editor can open them as a pre-filled new version. Nothing changes until the
brewer saves that version; then the diagnosis records which version it became.
"""

from __future__ import annotations

import json
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Literal, Protocol

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.ai_client import AiClient
from brewing_api.application.ai_review import (
    GRAMS_PER_LB,
    GRAMS_PER_OZ,
    LITERS_PER_GAL,
    _gravity,
    _tasting,
)
from brewing_api.application.errors import NotFoundError
from brewing_api.application.lab_readings import list_readings
from brewing_api.application.planned_vs_actual import planned_vs_actual
from brewing_api.application.recipe_checks import run_checks
from brewing_api.application.recipe_process import process_view
from brewing_api.domain.ai.models import BatchDiagnosis
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.lab.models import LabBatch, SensoryTarget, Tasting
from brewing_api.domain.recipes.models import Recipe, RecipeIngredient, RecipeVersion

# ---------- what the model answers ----------


class Finding(BaseModel):
    topic: Literal[
        "efficiency",
        "volume",
        "attenuation",
        "fermentation",
        "flavor",
        "aroma",
        "appearance",
        "mouthfeel",
        "water",
        "process",
        "record",
    ]
    observed: str = Field(description="What the data shows, with the numbers")
    likely_cause: str = Field(description="The most likely brewing cause")
    evidence: str = Field(description="Which readings, tastings or notes this rests on")
    confidence: Literal["low", "medium", "high"]


class RecipeChange(BaseModel):
    kind: Literal[
        "ingredient_amount",
        "ingredient_time",
        "remove_ingredient",
        "mash_temperature",
        "mash_ph",
        "fermentation_temperature",
        "other",
    ] = Field(
        description="ingredient_* and remove_ingredient need `line`; mash_temperature and "
        "fermentation_temperature need `step`; use other for anything the recipe has no "
        "field for (process, new ingredients, pitching, oxygen)"
    )
    line: int | None = Field(default=None, description="Ingredient line number from the input")
    step: int | None = Field(default=None, description="Mash or fermentation step number")
    value: float | None = Field(
        default=None,
        description="The new value: amount in the line's own unit (lb, oz, gal or as shown), "
        "minutes, degrees F, or pH",
    )
    change: str = Field(description="The change in a few words, US units")
    why: str = Field(description="The finding or evidence behind it")
    confidence: Literal["low", "medium", "high"]


class Diagnosis(BaseModel):
    summary: str = Field(description="Two or three sentences: how the batch went and why")
    findings: list[Finding] = Field(description="Most important first, at most five")
    next_version: list[RecipeChange] = Field(
        description="Changes for the next version, most important first, at most five"
    )
    change_note: str = Field(description="One line for the new version, under 200 characters")
    measure_next_time: list[str] = Field(description="Readings or tastings to take next batch")


class Diagnoser(Protocol):
    model: str

    def diagnose(self, context: dict) -> Diagnosis: ...


SYSTEM_PROMPT = """You diagnose finished homebrew batches for an experienced all-grain \
brewer (10-gallon batches) who wants each batch to be better than the last.

You get one batch as JSON: the recipe version as planned (ingredients with line \
numbers, mash and fermentation steps with step numbers, water, taste target), what \
was measured (planned vs actual with ok/warn/off bands, the brewhouse efficiency the \
gravities imply, brew-day readings and the notes written that day, a daily summary of \
the fermentation readings from the Tilt or by hand with the brewer's comments), and \
how it tasted (BJCP-style tastings, off-flavors, the brewer's 1-5 rating and review). \
Earlier batches of the same recipe are listed for comparison.

How to diagnose:
- Explain the result from the evidence. Measured data and tastings outweigh estimates. \
Connect causes to effects (for example: high pitch temperature in the Tilt log and an \
ester note in the tasting). Say what each finding rests on.
- When the record is too thin to tell, say so and put the missing reading in \
measure_next_time instead of guessing.
- Then draft the next version: at most five changes, most important first, each small \
enough to judge in one batch. Prefer one clear fix over many tweaks. Use the line and \
step numbers from the input, and give the new value in that line's own unit (lb, oz, \
gal), minutes, degrees F or pH. A gravity or efficiency miss usually means changing \
grain amounts, not the efficiency setting. Anything the recipe has no field for goes \
in kind "other".
- Use US units and give gravity as SG with Plato in brackets.
- Be direct and brief. No praise padding."""


# ---------- what the model sees ----------


def _us(amount: Decimal, unit: str, category: str) -> tuple[str, Decimal]:
    """Display unit for a line and the stored units per display unit."""
    if unit == "g":
        if category == "FERMENTABLE" or amount >= GRAMS_PER_LB:
            return "lb", GRAMS_PER_LB
        return "oz", GRAMS_PER_OZ
    if unit == "L":
        return "gal", LITERS_PER_GAL
    return unit, Decimal(1)


def _f(celsius) -> float | None:
    if celsius in (None, ""):
        return None
    return round(float(Decimal(str(celsius))) * 1.8 + 32, 1)


def _gal(liters) -> float | None:
    if liters in (None, ""):
        return None
    return round(float(Decimal(str(liters)) / LITERS_PER_GAL), 2)


def _pva_us(row: dict) -> dict:
    metric = row["metric"]
    if "gravity" in metric or metric in ("og", "fg"):
        convert, name = _gravity, metric
    elif metric.endswith("_liters"):
        convert, name = _gal, metric.replace("_liters", "_gal")
    else:
        convert, name = (lambda v: None if v is None else round(float(v), 1)), metric
    out = {"metric": name, "planned": convert(row["planned"]), "actual": convert(row["actual"])}
    out["status"] = row["status"]
    if metric.endswith("_liters") and row["difference"] is not None:
        out["difference_percent"] = round(float(row["difference"]) * 100, 1)
    return out


def tilt_summary(readings: list) -> dict | None:
    """The Tilt log as one row per day since the first reading, plus the headline numbers."""
    readings = [r for r in readings if r.gravity is not None or r.temperature_c is not None]
    if not readings:
        return None
    start = readings[0].taken_at
    days: dict[int, list] = {}
    for reading in readings:
        days.setdefault((reading.taken_at - start) // timedelta(days=1), []).append(reading)
    daily = []
    for day, group in sorted(days.items()):
        gravities = [r.gravity for r in group if r.gravity is not None]
        temps = [r.temperature_c for r in group if r.temperature_c is not None]
        daily.append(
            {
                "day": day,
                "gravity": round(float(gravities[-1]), 4) if gravities else None,
                "temp_f_low": _f(min(temps)) if temps else None,
                "temp_f_high": _f(max(temps)) if temps else None,
            }
        )
    gravities = [r for r in readings if r.gravity is not None]
    summary = {
        "readings": len(readings),
        "days_logged": round((readings[-1].taken_at - start) / timedelta(days=1), 1),
        # A long lagering log keeps its first days, where most faults start.
        "daily": daily if len(daily) <= 45 else daily[:30] + daily[-15:],
    }
    comments = [
        {"day": (r.taken_at - start) // timedelta(days=1), "comment": r.comment}
        for r in readings
        if getattr(r, "comment", None)
    ]
    if comments:
        summary["comments"] = comments[-40:]
    if gravities:
        first, last = gravities[0], gravities[-1]
        summary["first_gravity"] = _gravity(first.gravity)
        summary["last_gravity"] = _gravity(last.gravity)
        # When the gravity got within 2 points of where it ended.
        settled = next(r for r in gravities if r.gravity - last.gravity <= Decimal("0.002"))
        summary["days_to_within_2_points_of_final"] = round(
            (settled.taken_at - start) / timedelta(days=1), 1
        )
    temps = [r.temperature_c for r in readings if r.temperature_c is not None]
    if temps:
        summary["temp_f_min"] = _f(min(temps))
        summary["temp_f_max"] = _f(max(temps))
    return summary


def _lines(db: Session, version_id: uuid.UUID):
    return list(
        db.execute(
            select(RecipeIngredient, Ingredient)
            .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
            .where(RecipeIngredient.recipe_version_id == version_id)
            .order_by(RecipeIngredient.amount.desc(), RecipeIngredient.id)
        ).tuples()
    )


def _brew_day_notes(db: Session, batch: LabBatch) -> list[str]:
    """What the brewer wrote on brew day, oldest first. The second fermenter of a split
    brew has its own record, so the shared brew day's notes come from the first."""
    records = [batch.brew_day]
    if batch.brewed_with_id:
        records.append(db.get(LabBatch, batch.brewed_with_id).brew_day)
    notes = [note for record in records for note in (record or {}).get("notes", {}).values()]
    return [note["text"] for note in sorted(notes, key=lambda note: note["at"])]


def _owned_batch(db: Session, user: User, batch_id: uuid.UUID) -> LabBatch:
    batch = db.scalar(select(LabBatch).where(LabBatch.id == batch_id, LabBatch.owner_id == user.id))
    if batch is None:
        raise NotFoundError("Batch not found")
    return batch


def build_context(db: Session, user: User, batch_id: uuid.UUID) -> tuple[dict, dict]:
    """The model's input (plain JSON, no ids) and the private map from its line and
    step numbers back to the version, used to resolve the draft."""
    batch = _owned_batch(db, user, batch_id)
    version = db.get(RecipeVersion, batch.recipe_version_id)
    recipe = db.get(Recipe, version.recipe_id)
    outputs = version.calculation_outputs or {}

    ingredients, line_map = [], {}
    for number, (line, ingredient) in enumerate(_lines(db, version.id), start=1):
        unit, factor = _us(line.amount, line.unit, ingredient.category)
        entry = {
            "line": number,
            "name": ingredient.name,
            "category": ingredient.category,
            "amount": round(float(line.amount / factor), 3),
            "unit": unit,
            "use": line.use_stage,
        }
        if line.timing_minutes is not None:
            entry["minutes"] = line.timing_minutes
        if line.hop_alpha_acid_percent is not None:
            entry["alpha_acid_percent"] = float(line.hop_alpha_acid_percent)
        if line.whirlpool_temperature_c is not None:
            entry["whirlpool_f"] = _f(line.whirlpool_temperature_c)
        color = (ingredient.attributes or {}).get("color_lovibond")
        if color is not None:
            entry["color_lovibond"] = color
        ingredients.append(entry)
        line_map[number] = {
            "ingredient_id": str(line.ingredient_id),
            "name": ingredient.name,
            "use_stage": line.use_stage,
            "timing_minutes": line.timing_minutes,
            "unit": line.unit,
            "display_unit": unit,
            "factor": str(factor),
            "amount": str(line.amount),
        }

    process = process_view(db, version)
    mash_steps = [
        {"step": i, "name": s["name"], "temp_f": _f(s["temperature_c"]), "minutes": s["minutes"]}
        for i, s in enumerate(process["mash"]["steps"], start=1)
    ]
    fermentation = process["fermentation"]
    ferm_steps = [
        {
            "step": i,
            "name": s.get("name"),
            "days": s.get("days"),
            "temp_f": _f(s.get("temperature_c")),
            "end_temp_f": _f(s.get("end_temperature_c")),
        }
        for i, s in enumerate((fermentation or {}).get("steps") or [], start=1)
    ]

    target = db.scalar(select(SensoryTarget).where(SensoryTarget.recipe_version_id == version.id))
    tastings = db.scalars(
        select(Tasting).where(Tasting.batch_id == batch.id).order_by(Tasting.tasted_on)
    )
    entries = (batch.brew_day or {}).get("entries", {})
    pva = planned_vs_actual(version, batch)
    efficiency = pva["efficiency"]

    earlier = []
    for other, number in db.execute(
        select(LabBatch, RecipeVersion.version_number)
        .join(RecipeVersion, RecipeVersion.id == LabBatch.recipe_version_id)
        .where(
            LabBatch.owner_id == user.id,
            RecipeVersion.recipe_id == recipe.id,
            LabBatch.id != batch.id,
        )
        .order_by(LabBatch.brew_date, LabBatch.created_at)
    ).tuples():
        totals = [
            t.total_score
            for t in db.scalars(select(Tasting).where(Tasting.batch_id == other.id))
            if t.total_score is not None
        ]
        earlier.append(
            {
                "version": number,
                "label": other.label,
                "brew_date": other.brew_date.isoformat() if other.brew_date else None,
                "og": _gravity(other.og),
                "fg": _gravity(other.fg),
                "rating_1_to_5": other.rating,
                "best_score_of_50": max(totals) if totals else None,
                "review": other.review,
            }
        )

    checks = run_checks(db, user, version.id)
    context = {
        "recipe": {
            "name": recipe.name,
            "version": version.version_number,
            "style": checks["style"],
            "batch_gal": _gal(version.batch_size_liters),
            "boil_minutes": version.boil_duration_minutes,
            "notes": version.notes,
        },
        "calculated": {
            "og": _gravity(outputs.get("og")),
            "fg": _gravity(outputs.get("fg_estimate")),
            "abv_percent": outputs.get("abv_percent_estimate"),
            "ibu": outputs.get("ibu_estimate"),
            "color_srm": outputs.get("color_srm_estimate"),
        },
        "ingredients": ingredients,
        "mash": {"ph_target": process["mash"]["ph"], "steps": mash_steps},
        "fermentation": None
        if fermentation is None
        else {"profile": fermentation.get("profile"), "steps": ferm_steps},
        "carbonation": process["carbonation"],
        "yeast_starter": process["yeast_starter"],
        "water_ppm": process["water"],
        "taste_target": None
        if target is None
        else {
            "summary": target.summary,
            "aroma": target.aroma,
            "appearance": target.appearance,
            "flavor": target.flavor,
            "mouthfeel": target.mouthfeel,
            "descriptors_0_to_5": target.descriptors,
        },
        "batch": {
            "label": batch.label,
            "brew_date": batch.brew_date.isoformat() if batch.brew_date else None,
            "packaged_on": batch.packaged_on.isoformat() if batch.packaged_on else None,
            "packaging": batch.packaging,
            "rating_1_to_5": batch.rating,
            "review": batch.review,
            "notes": batch.notes,
            "brew_day_readings": {
                "mash_temp_f": _f(entries.get("mash_temperature_c")),
                "mash_ph": entries.get("mash_ph"),
                "pitch_temp_f": _f(entries.get("pitch_temperature_c")),
                "strike_water_temp_f": _f(entries.get("strike_temperature_c")),
                "mash_gravity": _gravity(entries.get("mash_gravity")),
                "postboil_gal": _gal(entries.get("postboil_volume_liters")),
            },
            "brew_day_notes": _brew_day_notes(db, batch),
        },
        "planned_vs_actual": [_pva_us(row) for row in pva["rows"]],
        "brewhouse_efficiency": None
        if efficiency is None
        else {
            "setting_percent": round(float(efficiency["setting_percent"]), 1),
            "implied_by_gravity_percent": round(float(efficiency["implied_percent"]), 1),
            "fermenter_volume_assumed": efficiency["volume_assumed"],
            "plausible": efficiency["plausible"],
        },
        "tilt": tilt_summary(list_readings(db, user, batch.id)),
        "tastings": [_tasting(t) for t in tastings],
        "earlier_batches_of_this_recipe": earlier,
    }
    steps = {
        "mash": [{"temperature_c": s["temperature_c"]} for s in process["mash"]["steps"]],
        "fermentation": [
            {"temperature_c": s.get("temperature_c")}
            for s in (fermentation or {}).get("steps") or []
        ],
    }
    return context, {"lines": line_map, "steps": steps}


# ---------- the draft ----------

AMOUNT_RANGE = (Decimal("0.25"), Decimal("4"))  # new amount as a multiple of the old


def _c(fahrenheit: float) -> str:
    return str(round((Decimal(str(fahrenheit)) - 32) * 5 / 9, 2))


def resolve_draft(changes: list[RecipeChange], refs: dict) -> list[dict]:
    """Each proposed change pinned to the version, or marked not applicable with why.
    Values outside sane brewing ranges are not applied (the brewer still sees them)."""
    draft = []
    for change in changes[:5]:
        item = {
            "kind": change.kind,
            "change": change.change,
            "why": change.why,
            "confidence": change.confidence,
            "applies": False,
        }
        problem = None
        value = change.value
        if change.kind in ("ingredient_amount", "ingredient_time", "remove_ingredient"):
            line = refs["lines"].get(change.line or 0)
            if line is None:
                problem = "No such ingredient line"
            else:
                item.update(
                    ingredient_id=line["ingredient_id"],
                    ingredient=line["name"],
                    use_stage=line["use_stage"],
                    timing_minutes=line["timing_minutes"],
                )
                if change.kind == "ingredient_amount":
                    old = Decimal(line["amount"])
                    new = None if value is None else Decimal(str(value)) * Decimal(line["factor"])
                    if new is None or new <= 0:
                        problem = "No new amount"
                    elif not AMOUNT_RANGE[0] * old <= new <= AMOUNT_RANGE[1] * old:
                        problem = "Amount change too large to apply automatically"
                    else:
                        item["amount"] = str(new.quantize(Decimal("0.0001")))
                        item["display_unit"] = line["display_unit"]
                elif change.kind == "ingredient_time":
                    if value is None or not 0 <= value <= 10080 or value != int(value):
                        problem = "Time must be whole minutes"
                    else:
                        item["minutes"] = int(value)
        elif change.kind in ("mash_temperature", "fermentation_temperature"):
            section = "mash" if change.kind == "mash_temperature" else "fermentation"
            steps = refs["steps"][section]
            index = (change.step or 1) - 1
            low, high = (140, 172) if section == "mash" else (32, 100)
            if not 0 <= index < len(steps):
                problem = f"No such {section} step"
            elif value is None or not low <= value <= high:
                problem = f"Temperature must be {low}-{high} F"
            else:
                item.update(step=index + 1, temperature_c=_c(value))
        elif change.kind == "mash_ph":
            if value is None or not 4.8 <= value <= 6.0:
                problem = "pH must be 4.8-6.0"
            else:
                item["ph"] = str(round(Decimal(str(value)), 2))
        else:
            problem = "No recipe field for this; do it by hand"
        if problem:
            item["problem"] = problem
        else:
            item["applies"] = True
        draft.append(item)
    return draft


class AiDiagnoser:
    def __init__(self, client: AiClient) -> None:
        self._client = client

    @property
    def model(self) -> str:
        return self._client.model

    def diagnose(self, context: dict) -> Diagnosis:
        prompt = "Diagnose this batch and draft the next version.\n\n" + json.dumps(
            context, indent=1, default=str
        )
        return self._client.ask(SYSTEM_PROMPT, prompt, Diagnosis, "diagnosis")


def request_diagnosis(
    db: Session, user: User, batch_id: uuid.UUID, diagnoser: Diagnoser
) -> BatchDiagnosis:
    context, refs = build_context(db, user, batch_id)
    result = diagnoser.diagnose(context)
    batch = db.get(LabBatch, batch_id)
    record = BatchDiagnosis(
        owner_id=user.id,
        batch_id=batch_id,
        recipe_version_id=batch.recipe_version_id,
        model=diagnoser.model,
        diagnosis=result.model_dump(),
        draft=resolve_draft(result.next_version, refs),
        context=context,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_diagnoses(db: Session, user: User, batch_id: uuid.UUID) -> list[BatchDiagnosis]:
    _owned_batch(db, user, batch_id)
    return list(
        db.scalars(
            select(BatchDiagnosis)
            .where(BatchDiagnosis.owner_id == user.id, BatchDiagnosis.batch_id == batch_id)
            .order_by(BatchDiagnosis.created_at.desc())
        )
    )


def get_diagnosis(db: Session, user: User, diagnosis_id: uuid.UUID) -> BatchDiagnosis:
    record = db.get(BatchDiagnosis, diagnosis_id)
    if record is None or record.owner_id != user.id:
        raise NotFoundError("Diagnosis not found")
    return record


def mark_accepted(
    db: Session, user: User, diagnosis_id: uuid.UUID, source_version_id: uuid.UUID, version_id
) -> None:
    """Called by the recipe editor's save: the drafted version now exists. Only a
    diagnosis of the version that was edited can be marked."""
    record = get_diagnosis(db, user, diagnosis_id)
    if record.recipe_version_id != source_version_id:
        raise NotFoundError("Diagnosis not found for this version")
    record.accepted_version_id = version_id
