"""Recipe history and best-batch compare (Release 3, no AI).

- ``version_changes``: what differs between two versions of a recipe, as short lines
  a brewer reads ("Citra boil 1.00 -> 1.50 oz", "Mash step 1 154 -> 151 F").
- ``recipe_history``: every version of a recipe, newest first, with its change note,
  numbers, the changes from the version before, and how each of its batches turned out.
- ``compare_batches``: one batch next to the best batch of the same recipe (or one the
  brewer picks), measured results side by side plus the recipe changes between them.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.ai_review import GRAMS_PER_LB, GRAMS_PER_OZ, LITERS_PER_GAL
from brewing_api.application.errors import DomainError, NotFoundError
from brewing_api.application.lab import tasting_summaries
from brewing_api.application.planned_vs_actual import planned_vs_actual
from brewing_api.application.recipe_process import process_view
from brewing_api.domain.ai.models import BatchDiagnosis
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.lab.models import LabBatch, LabReading, Tasting
from brewing_api.domain.recipes.models import Recipe, RecipeIngredient, RecipeVersion

STAGE = {
    "MASH": "mash",
    "FIRST_WORT": "first wort",
    "BOIL": "boil",
    "WHIRLPOOL": "whirlpool",
    "DRY_HOP": "dry hop",
    "FERMENTATION": "ferment",
    "PACKAGING": "package",
    "MISCELLANEOUS": "other",
}


# ---------- version changes ----------


def _amount(amount: Decimal, unit: str, category: str) -> str:
    if unit == "g":
        if category == "FERMENTABLE":
            return f"{amount / GRAMS_PER_LB:.2f} lb"
        return f"{amount / GRAMS_PER_OZ:.2f} oz"
    if unit == "L":
        return f"{amount / LITERS_PER_GAL:.2f} gal"
    return f"{amount.normalize():f} {unit}"


def _f(celsius) -> str | None:
    if celsius in (None, ""):
        return None
    return f"{float(Decimal(str(celsius))) * 1.8 + 32:.0f} F"


def _lines(db: Session, version_id: uuid.UUID) -> dict[tuple, list]:
    """Lines keyed by (ingredient, use), in a stable order so repeats pair up."""
    grouped: dict[tuple, list] = {}
    rows = db.execute(
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.recipe_version_id == version_id)
        .order_by(RecipeIngredient.timing_minutes.desc().nulls_last(), RecipeIngredient.amount)
    ).tuples()
    for line, ingredient in rows:
        grouped.setdefault((ingredient.id, line.use_stage), []).append((line, ingredient))
    return grouped


def _line_text(line, ingredient) -> str:
    when = STAGE.get(line.use_stage, line.use_stage.lower())
    if line.timing_minutes is not None and line.use_stage not in ("MASH",):
        when += f" {line.timing_minutes} min"
    return f"{ingredient.name} {when}"


def _ingredient_changes(db: Session, old_id: uuid.UUID, new_id: uuid.UUID) -> list[dict]:
    old, new = _lines(db, old_id), _lines(db, new_id)
    changes = []
    for key in list(old) + [k for k in new if k not in old]:
        before, after = old.get(key, []), new.get(key, [])
        for index in range(max(len(before), len(after))):
            a = before[index] if index < len(before) else None
            b = after[index] if index < len(after) else None
            if a and not b:
                line, ing = a
                amount = _amount(line.amount, line.unit, ing.category)
                text = f"Removed {_line_text(line, ing)} ({amount})"
                changes.append({"area": "ingredients", "text": text})
            elif b and not a:
                line, ing = b
                amount = _amount(line.amount, line.unit, ing.category)
                text = f"Added {_line_text(line, ing)} ({amount})"
                changes.append({"area": "ingredients", "text": text})
            else:
                (la, ing), (lb, _) = a, b
                parts = []
                if la.amount != lb.amount:
                    parts.append(
                        f"{_amount(la.amount, la.unit, ing.category)} -> "
                        f"{_amount(lb.amount, lb.unit, ing.category)}"
                    )
                if la.timing_minutes != lb.timing_minutes:
                    parts.append(f"{la.timing_minutes} -> {lb.timing_minutes} min")
                if (la.hop_alpha_acid_percent or None) != (lb.hop_alpha_acid_percent or None):
                    parts.append(
                        f"AA {la.hop_alpha_acid_percent:.1f} -> {lb.hop_alpha_acid_percent:.1f}%"
                        if la.hop_alpha_acid_percent and lb.hop_alpha_acid_percent
                        else "alpha acid changed"
                    )
                if parts:
                    name = f"{ing.name} {STAGE.get(la.use_stage, la.use_stage.lower())}"
                    changes.append({"area": "ingredients", "text": f"{name}: {', '.join(parts)}"})
    return changes


def _step_changes(label: str, before: list[dict], after: list[dict], minutes_key: str) -> list:
    changes = []
    for index in range(max(len(before), len(after))):
        a = before[index] if index < len(before) else None
        b = after[index] if index < len(after) else None
        number = f"{label} step {index + 1}"
        if a and not b:
            changes.append(f"Removed {number} ({a.get('name')})")
        elif b and not a:
            changes.append(f"Added {number}: {b.get('name')} {_f(b.get('temperature_c'))}")
        else:
            parts = []
            if _f(a.get("temperature_c")) != _f(b.get("temperature_c")):
                parts.append(f"{_f(a.get('temperature_c'))} -> {_f(b.get('temperature_c'))}")
            if str(a.get(minutes_key)) != str(b.get(minutes_key)):
                unit = "min" if minutes_key == "minutes" else "days"
                parts.append(f"{a.get(minutes_key)} -> {b.get(minutes_key)} {unit}")
            if parts:
                changes.append(f"{number} ({b.get('name')}): {', '.join(parts)}")
    return changes


def _calc(version: RecipeVersion, key: str):
    value = (version.calculation_outputs or {}).get(key)
    return None if value in (None, "") else Decimal(str(value))


def version_changes(db: Session, old: RecipeVersion, new: RecipeVersion) -> list[dict]:
    """What changed from ``old`` to ``new``: ingredients, process, size and numbers."""
    changes = _ingredient_changes(db, old.id, new.id)
    p_old, p_new = process_view(db, old), process_view(db, new)
    for text in _step_changes("Mash", p_old["mash"]["steps"], p_new["mash"]["steps"], "minutes"):
        changes.append({"area": "mash", "text": text})
    if p_old["mash"]["ph"] != p_new["mash"]["ph"]:
        changes.append(
            {"area": "mash", "text": f"Mash pH {p_old['mash']['ph']} -> {p_new['mash']['ph']}"}
        )
    ferm_old = (p_old["fermentation"] or {}).get("steps") or []
    ferm_new = (p_new["fermentation"] or {}).get("steps") or []
    for text in _step_changes("Ferment", ferm_old, ferm_new, "days"):
        changes.append({"area": "fermentation", "text": text})
    if (p_old["water"] or None) != (p_new["water"] or None):
        changes.append({"area": "water", "text": "Water profile changed"})
    if old.target_carbonation_volumes != new.target_carbonation_volumes:
        changes.append(
            {
                "area": "packaging",
                "text": f"Carbonation {old.target_carbonation_volumes} -> "
                f"{new.target_carbonation_volumes} vol",
            }
        )
    if old.batch_size_liters != new.batch_size_liters and old.batch_size_liters:
        changes.append(
            {
                "area": "batch",
                "text": f"Batch size {old.batch_size_liters / LITERS_PER_GAL:.2f} -> "
                f"{(new.batch_size_liters or 0) / LITERS_PER_GAL:.2f} gal",
            }
        )
    if old.boil_duration_minutes != new.boil_duration_minutes:
        changes.append(
            {
                "area": "batch",
                "text": f"Boil {old.boil_duration_minutes} -> {new.boil_duration_minutes} min",
            }
        )
    if old.equipment_profile_id != new.equipment_profile_id and new.equipment_profile_id:
        equipment = db.get(EquipmentProfile, new.equipment_profile_id)
        changes.append({"area": "batch", "text": f"Equipment now {equipment.name}"})
    if (old.style_name or None) != (new.style_name or None):
        changes.append({"area": "batch", "text": f"Style now {new.style_name or 'none'}"})
    numbers = []
    for key, label, places in (
        ("og", "OG", 3),
        ("ibu_estimate", "IBU", 0),
        ("color_srm_estimate", "SRM", 1),
    ):
        a, b = _calc(old, key), _calc(new, key)
        if a is not None and b is not None and round(a, places) != round(b, places):
            numbers.append(f"{label} {a:.{places}f} -> {b:.{places}f}")
    if numbers:
        changes.append({"area": "numbers", "text": "Estimated " + ", ".join(numbers)})
    return changes


# ---------- batch results ----------


def _tilt(db: Session, batch_id: uuid.UUID) -> dict:
    readings = list(
        db.scalars(
            select(LabReading).where(LabReading.batch_id == batch_id).order_by(LabReading.taken_at)
        )
    )
    temps = [r.temperature_c for r in readings if r.temperature_c is not None]
    gravities = [r for r in readings if r.gravity is not None]
    days = None
    if gravities:
        final = gravities[-1].gravity
        settled = next(r for r in gravities if r.gravity - final <= Decimal("0.002"))
        days = round((settled.taken_at - readings[0].taken_at) / timedelta(days=1), 1)
    return {
        "max_temperature_c": str(max(temps)) if temps else None,
        "min_temperature_c": str(min(temps)) if temps else None,
        "days_to_final_gravity": days,
    }


def _result(db: Session, batch: LabBatch, version: RecipeVersion, summary: dict) -> dict:
    og, fg = batch.og, batch.fg
    attenuation = abv = None
    if og and fg and og > 1 and fg < og:
        attenuation = round((og - fg) / (og - 1) * 100, 1)
        abv = round((og - fg) * Decimal("131.25"), 2)
    efficiency = planned_vs_actual(version, batch)["efficiency"]
    entries = (batch.brew_day or {}).get("entries", {})
    tastings = list(db.scalars(select(Tasting).where(Tasting.batch_id == batch.id)))
    matches = [t.target_match for t in tastings if t.target_match is not None]
    off = sorted({flavor for t in tastings for flavor in (t.off_flavors or [])})
    return {
        "batch_id": batch.id,
        "label": batch.label,
        "version_id": version.id,
        "version_number": version.version_number,
        "brew_date": batch.brew_date,
        "packaged_on": batch.packaged_on,
        "og": og,
        "fg": fg,
        "attenuation_percent": attenuation,
        "abv_percent": abv,
        "fermenter_volume_liters": batch.fermenter_volume_liters,
        "efficiency_percent": None
        if efficiency is None or not efficiency["plausible"]
        else round(Decimal(efficiency["implied_percent"]), 1),
        "mash_temperature_c": entries.get("mash_temperature_c"),
        "mash_ph": entries.get("mash_ph"),
        "pitch_temperature_c": entries.get("pitch_temperature_c"),
        **_tilt(db, batch.id),
        "rating": batch.rating,
        "best_score": summary.get("best_score"),
        "average_score": summary.get("average_score"),
        "tasting_count": summary.get("tasting_count", 0),
        "target_match": round(sum(matches) / len(matches), 1) if matches else None,
        "off_flavors": off,
        "review": batch.review,
    }


def batch_result(db: Session, batch: LabBatch) -> dict:
    """One batch's measured and tasted results, as the compare table shows them."""
    version = db.get(RecipeVersion, batch.recipe_version_id)
    return _result(db, batch, version, _summaries(db, [batch.id]).get(batch.id, {}))


def _rank(batch: LabBatch, summary: dict) -> tuple:
    """Best = highest rating, then best scoresheet total, then closest to target."""
    return (batch.rating or 0, summary.get("best_score") or 0, summary.get("best_match") or 0)


def _recipe_batches(db: Session, user: User, recipe_id: uuid.UUID):
    return list(
        db.execute(
            select(LabBatch, RecipeVersion)
            .join(RecipeVersion, RecipeVersion.id == LabBatch.recipe_version_id)
            .where(LabBatch.owner_id == user.id, RecipeVersion.recipe_id == recipe_id)
            .order_by(LabBatch.brew_date, LabBatch.created_at)
        ).tuples()
    )


def _summaries(db: Session, batch_ids: list[uuid.UUID]) -> dict:
    summaries = tasting_summaries(db, batch_ids)
    for tasting in db.scalars(select(Tasting).where(Tasting.batch_id.in_(batch_ids))):
        if tasting.target_match is not None:
            entry = summaries[tasting.batch_id]
            entry["best_match"] = max(entry.get("best_match") or 0, tasting.target_match)
    return summaries


def compare_batches(
    db: Session, user: User, batch_id: uuid.UUID, with_batch_id: uuid.UUID | None = None
) -> dict:
    batch = db.scalar(select(LabBatch).where(LabBatch.id == batch_id, LabBatch.owner_id == user.id))
    if batch is None:
        raise NotFoundError("Batch not found")
    version = db.get(RecipeVersion, batch.recipe_version_id)
    rows = _recipe_batches(db, user, version.recipe_id)
    summaries = _summaries(db, [b.id for b, _ in rows])
    others = [(b, v) for b, v in rows if b.id != batch.id]

    best_id = None
    ranked = [(b, v) for b, v in others if _rank(b, summaries.get(b.id, {})) > (0, 0, 0)]
    if ranked:
        best_id = max(ranked, key=lambda bv: _rank(bv[0], summaries.get(bv[0].id, {})))[0].id
    chosen_id = with_batch_id or best_id
    chosen = next(((b, v) for b, v in others if b.id == chosen_id), None)
    if with_batch_id and chosen is None:
        raise DomainError("Pick another batch of the same recipe", 422)

    this_result = _result(db, batch, version, summaries.get(batch.id, {}))
    mine = _rank(batch, summaries.get(batch.id, {}))
    this_is_best = (
        mine > (0, 0, 0)
        and bool(others)
        and all(mine > _rank(b, summaries.get(b.id, {})) for b, _ in others)
    )
    return {
        "batch": this_result,
        "other": None
        if chosen is None
        else _result(db, chosen[0], chosen[1], summaries.get(chosen[0].id, {})),
        "other_is_best": chosen is not None and chosen[0].id == best_id,
        "this_is_best": this_is_best,
        "recipe_changes": []
        if chosen is None or chosen[1].id == version.id
        else version_changes(db, chosen[1], version),
        "choices": [
            {
                "batch_id": b.id,
                "label": b.label,
                "version_number": v.version_number,
                "brew_date": b.brew_date,
                "rating": b.rating,
                "best_score": summaries.get(b.id, {}).get("best_score"),
            }
            for b, v in others
        ],
    }


# ---------- recipe history ----------


def recipe_history(db: Session, user: User, recipe_id: uuid.UUID) -> dict:
    recipe = db.get(Recipe, recipe_id)
    if recipe is None or recipe.owner_id != user.id:
        raise NotFoundError("Recipe not found")
    versions = list(
        db.scalars(
            select(RecipeVersion)
            .where(RecipeVersion.recipe_id == recipe.id)
            .order_by(RecipeVersion.version_number)
        )
    )
    rows = _recipe_batches(db, user, recipe.id)
    summaries = _summaries(db, [b.id for b, _ in rows])
    ranked = [b for b, _ in rows if _rank(b, summaries.get(b.id, {})) > (0, 0, 0)]
    best_id = max(ranked, key=lambda b: _rank(b, summaries.get(b.id, {}))).id if ranked else None
    from_diagnosis = {
        d.accepted_version_id: d
        for d in db.scalars(
            select(BatchDiagnosis).where(
                BatchDiagnosis.owner_id == user.id,
                BatchDiagnosis.accepted_version_id.in_([v.id for v in versions]),
            )
        )
    }
    labels = {b.id: b.label for b, _ in rows}
    out = []
    previous = None
    for version in versions:
        outputs = version.calculation_outputs or {}
        diagnosis = from_diagnosis.get(version.id)
        out.append(
            {
                "version_id": version.id,
                "version_number": version.version_number,
                "created_at": version.created_at,
                "change_note": version.change_note,
                "og": outputs.get("og"),
                "fg": outputs.get("fg_estimate"),
                "abv_percent": outputs.get("abv_percent_estimate"),
                "ibu": outputs.get("ibu_estimate"),
                "color_srm": outputs.get("color_srm_estimate"),
                "changes": [] if previous is None else version_changes(db, previous, version),
                "from_diagnosis": None
                if diagnosis is None
                else {
                    "batch_id": diagnosis.batch_id,
                    "batch_label": labels.get(diagnosis.batch_id),
                },
                "batches": [
                    {
                        "batch_id": b.id,
                        "label": b.label,
                        "brew_date": b.brew_date,
                        "og": b.og,
                        "fg": b.fg,
                        "rating": b.rating,
                        "best_score": summaries.get(b.id, {}).get("best_score"),
                        "is_best": b.id == best_id,
                    }
                    for b, v in rows
                    if v.id == version.id
                ],
            }
        )
        previous = version
    out.reverse()
    return {"recipe_id": recipe.id, "name": recipe.name, "versions": out}
