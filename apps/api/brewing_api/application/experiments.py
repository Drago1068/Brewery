"""Planned experiments: brew a recipe as it is and with one thing changed, compare the two
beers blind, and decide.

The change is applied to an exact copy of the recipe version, so nothing else can differ on
paper. After brewing, ``fair_checks`` looks at what was measured: apart from the change, the
two batches should have gone the same way. ``verdict`` turns the triangle tests, preferences
and scores into plain words and a suggestion; the brewer makes the decision.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from brewing_api.application.errors import ConflictError, DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.application.fermentation import stages
from brewing_api.application.qa_panels import (
    list_panels,
    preferences,
    triangle_odds,
)
from brewing_api.application.recipe_actions import (
    _brewed_counts,
    _copy_children,
    _delete_version_rows,
    _new_version_row,
    _recalculate,
)
from brewing_api.application.recipe_history import (
    STAGE,
    _amount,
    _f,
    batch_result,
    version_changes,
)
from brewing_api.application.recipe_process import _replace_mash_steps, get_detail, process_view
from brewing_api.application.recipes import get_owned_version
from brewing_api.application.split_brew import in_fermenter
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.lab.models import Experiment, LabBatch, QaPanel, QaResponse, Tasting
from brewing_api.domain.recipes.models import Recipe, RecipeIngredient, RecipeVersion

LINE_KINDS = ("ingredient_amount", "ingredient_time", "swap_ingredient", "remove_ingredient")
HALF = Decimal("0.5")

# How far apart two batches may be, beyond what the change itself should cause.
BANDS = {
    "og": Decimal("0.003"),
    "mash_temperature_c": Decimal("1.2"),  # 2 F
    "mash_ph": Decimal("0.1"),
    "pitch_temperature_c": Decimal("1.7"),  # 3 F
    "max_temperature_c": Decimal("1.7"),
}
PACKAGED_APART_DAYS = 7
# Fewer than an even chance of showing a real difference: "no difference" settles nothing.
WEAK_TEST_PERCENT = 50


def _owned(db: Session, user: User, experiment_id: uuid.UUID) -> Experiment:
    experiment = db.get(Experiment, experiment_id)
    if experiment is None or experiment.owner_id != user.id:
        raise NotFoundError("Experiment not found")
    return experiment


# ---------- the change ----------


def _find_line(db: Session, version_id: uuid.UUID, wanted) -> RecipeIngredient:
    for line in db.scalars(
        select(RecipeIngredient).where(RecipeIngredient.recipe_version_id == version_id)
    ):
        if (line.ingredient_id, line.use_stage, line.timing_minutes, line.amount) == (
            wanted.ingredient_id,
            wanted.use_stage,
            wanted.timing_minutes,
            wanted.amount,
        ):
            return line
    raise DomainError("That ingredient line is not in this recipe version. Reload the page.")


def _when(line: RecipeIngredient) -> str:
    text = STAGE.get(line.use_stage, line.use_stage.lower())
    if line.timing_minutes and line.use_stage in ("BOIL", "FIRST_WORT", "WHIRLPOOL"):
        text += f" {line.timing_minutes} min"
    return text


def _attenuation(ingredient: Ingredient) -> Decimal | None:
    """The yeast's average, as the recipe editor uses it."""
    a = ingredient.attributes or {}
    given = [a.get("min_attenuation_percent"), a.get("max_attenuation_percent")]
    values = [Decimal(str(v)) for v in given if v not in (None, "")]
    if not values and a.get("attenuation_percent") not in (None, ""):
        values = [Decimal(str(a["attenuation_percent"]))]
    average = sum(values) / len(values) / 100 if values else Decimal(0)
    return min(average, Decimal(1)) if average > 0 else None


def _change_line(db: Session, user: User, version: RecipeVersion, change) -> str:
    line = _find_line(db, version.id, change.line)
    ingredient = db.get(Ingredient, line.ingredient_id)
    if change.kind == "ingredient_amount":
        if change.amount == line.amount:
            raise DomainError("The new amount is the same as the old one.")
        before = _amount(line.amount, line.unit, ingredient.category)
        line.amount = change.amount
        after = _amount(line.amount, line.unit, ingredient.category)
        return f"{ingredient.name} {_when(line)} {before} to {after}"
    if change.kind == "ingredient_time":
        if change.minutes == line.timing_minutes:
            raise DomainError("The new time is the same as the old one.")
        before = "no time" if line.timing_minutes is None else f"{line.timing_minutes} min"
        line.timing_minutes = change.minutes
        stage = STAGE.get(line.use_stage, line.use_stage.lower())
        return f"{ingredient.name} {stage} {before} to {change.minutes} min"
    amount = _amount(line.amount, line.unit, ingredient.category)
    if change.kind == "remove_ingredient":
        db.delete(line)
        return f"Without {ingredient.name} {_when(line)} ({amount})"
    other = db.get(Ingredient, change.ingredient_id)
    if other is None or other.owner_id != user.id:
        raise NotFoundError("Ingredient not found")
    if other.id == ingredient.id:
        raise DomainError("Pick a different ingredient to swap in.")
    if other.category != ingredient.category or other.canonical_unit != line.unit:
        raise DomainError(f"Swap {ingredient.name} for the same kind of ingredient.")
    line.ingredient_id = other.id
    line.ingredient_lot_id = None
    line.hop_alpha_acid_percent = None  # the new hop's own alpha acid
    if other.category == "YEAST":
        version.apparent_attenuation = _attenuation(other) or version.apparent_attenuation
    swap = f"{other.name} instead of {ingredient.name}"
    return swap if other.category == "YEAST" else f"{swap} ({_when(line)}, {amount})"


def _step(steps: list[dict], number: int | None, what: str) -> dict:
    if not number or number > len(steps):
        raise DomainError(f"This recipe has no {what} step {number or ''}".rstrip() + ".")
    return steps[number - 1]


def _change_process(db: Session, version: RecipeVersion, change) -> str:
    view = process_view(db, version)
    if change.kind == "mash_ph":
        before = version.target_mash_ph
        if before == change.ph:
            raise DomainError("The new pH is the same as the old one.")
        version.target_mash_ph = change.ph
        return f"Mash pH {f'{before:.2f}' if before else 'not set'} to {change.ph:.2f}"
    if change.kind == "mash_temperature":
        steps = view["mash"]["steps"]
        what = "Mash"
    else:
        steps = [dict(step) for step in (view["fermentation"] or {}).get("steps") or []]
        what = "Ferment"
    step = _step(steps, change.step, "mash" if what == "Mash" else "fermentation")
    before = _f(step.get("temperature_c"))
    after = _f(change.temperature_c)
    if before == after:
        raise DomainError("The new temperature is the same as the old one.")
    step["temperature_c"] = str(change.temperature_c)
    if what == "Mash":
        _replace_mash_steps(
            db,
            version,
            [
                SimpleNamespace(
                    name=s["name"],
                    temperature_c=Decimal(str(s["temperature_c"])),
                    minutes=s["minutes"] or 0,
                )
                for s in steps
                if s["temperature_c"] is not None
            ],
        )
    else:
        detail = get_detail(db, version.id)
        detail.fermentation = {**detail.fermentation, "steps": steps}
    name = "" if len(steps) == 1 else f" ({step['name']})"
    return f"{what} {before.replace(' F', '')} to {after.replace(' F', '')}°F{name}"


def _next_number(db: Session, recipe_id: uuid.UUID) -> int:
    latest = db.scalar(
        select(func.max(RecipeVersion.version_number)).where(RecipeVersion.recipe_id == recipe_id)
    )
    return (latest or 0) + 1


def _newest(db: Session, recipe_id: uuid.UUID) -> uuid.UUID:
    return db.scalar(
        select(RecipeVersion.id)
        .where(RecipeVersion.recipe_id == recipe_id)
        .order_by(RecipeVersion.version_number.desc())
        .limit(1)
    )


def _copy(db: Session, source: RecipeVersion) -> RecipeVersion:
    version = _new_version_row(source, source.recipe_id, _next_number(db, source.recipe_id))
    version.source_record = source.source_record  # same recipe: keep its import link
    db.add(version)
    db.flush()
    _copy_children(db, source, version, lines=True)
    db.flush()
    return version


def _changed_version(
    db: Session, user: User, control: RecipeVersion, change
) -> tuple[RecipeVersion, str]:
    """The control version with exactly one thing changed, saved as the recipe's next version."""
    version = _copy(db, control)
    if change.kind in LINE_KINDS:
        text = _change_line(db, user, version, change)
    else:
        text = _change_process(db, version, change)
    db.flush()
    lines = list(
        db.scalars(select(RecipeIngredient).where(RecipeIngredient.recipe_version_id == version.id))
    )
    _recalculate(db, user, version, lines)
    version.change_note = f"Experiment: {text}"
    db.flush()
    return version, text


def _wort(db: Session, version: RecipeVersion) -> tuple:
    """Everything that decides the wort. Two versions with the same wort can share a brew day."""
    lines = sorted(
        (
            str(line.ingredient_id),
            line.use_stage,
            line.timing_minutes or 0,
            line.amount,
            line.hop_alpha_acid_percent or 0,
            line.whirlpool_temperature_c or 0,
        )
        for line in db.scalars(
            select(RecipeIngredient).where(RecipeIngredient.recipe_version_id == version.id)
        )
        if not in_fermenter(line.use_stage)
    )
    view = process_view(db, version)
    return (
        lines,
        [(_f(s["temperature_c"]), s["minutes"]) for s in view["mash"]["steps"]],
        version.target_mash_ph,
        view["water"],
        version.boil_duration_minutes,
        version.batch_size_liters,
        version.equipment_profile_id,
    )


# ---------- setting up ----------


def _batch_in(db: Session, user: User, batch_id: uuid.UUID, version_id: uuid.UUID) -> LabBatch:
    batch = db.get(LabBatch, batch_id)
    if batch is None or batch.owner_id != user.id:
        raise NotFoundError("Batch not found")
    if batch.recipe_version_id != version_id:
        raise DomainError("Pick a batch of the same recipe version.")
    return batch


def _new_batch(db: Session, experiment: Experiment, arm: str) -> LabBatch:
    split = experiment.design == "split"
    control = experiment.control_batch_id
    suffix = " · A as is" if arm == "control" else " · B changed"
    batch = LabBatch(
        owner_id=experiment.owner_id,
        recipe_version_id=getattr(experiment, f"{arm}_version_id"),
        label=experiment.title[: 160 - len(suffix)] + suffix,
        wort_share=HALF if split else None,
        brewed_with_id=control if split and arm == "variant" else None,
    )
    db.add(batch)
    db.flush()
    setattr(experiment, f"{arm}_batch_id", batch.id)
    other = db.get(LabBatch, experiment.variant_batch_id) if experiment.variant_batch_id else None
    if split and arm == "control" and other is not None:
        other.brewed_with_id = batch.id
    return batch


def create_experiment(db: Session, user: User, command) -> dict:
    control = get_owned_version(db, user, command.control_version_id)
    recipe = db.get(Recipe, control.recipe_id)
    change = command.change
    if change.kind == "process":
        variant, text = control, change.text.strip()
    elif change.kind == "version":
        variant = get_owned_version(db, user, change.version_id)
        if variant.recipe_id != control.recipe_id:
            raise DomainError("Pick two versions of the same recipe.")
        if variant.id == control.id:
            raise DomainError("Pick a different version to compare with.")
        text = f"v{control.version_number} against v{variant.version_number}"
    else:
        variant, text = _changed_version(db, user, control, change)
    if command.design == "split":
        if command.control_batch_id:
            raise DomainError("A split brew needs both fermenters filled on the same brew day.")
        if _wort(db, control) != _wort(db, variant):
            raise DomainError(
                "This change is made before the wort reaches the fermenter, so one wort can't "
                "serve both beers. Brew two batches instead."
            )
    experiment = Experiment(
        owner_id=user.id,
        title=((command.title or "").strip() or f"{recipe.name}: {text}")[:160],
        expectation=(command.expectation or "").strip() or None,
        # "linked": batches that existed before, so deleting the plan never removes them.
        change={
            "kind": change.kind,
            "text": text,
            "linked": [str(command.control_batch_id)] if command.control_batch_id else [],
        },
        design=command.design,
        planned_tasters=command.planned_tasters,
        control_version_id=control.id,
        variant_version_id=variant.id,
    )
    db.add(experiment)
    db.flush()
    if command.control_batch_id:
        existing = _batch_in(db, user, command.control_batch_id, control.id)
        experiment.control_batch_id = existing.id
    else:
        _new_batch(db, experiment, "control")
    _new_batch(db, experiment, "variant")
    audit(db, user.id, "EXPERIMENT_CREATED", "Experiment", experiment.id, {"change": text})
    db.commit()
    return experiment_detail(db, user, experiment.id)


def set_batch(db: Session, user: User, experiment_id: uuid.UUID, command) -> dict:
    """Replace a cancelled batch: a new one, or one already brewed from that version."""
    experiment = _owned(db, user, experiment_id)
    if getattr(experiment, f"{command.arm}_batch_id"):
        raise ConflictError("This side of the experiment already has a batch.")
    if command.batch_id is None:
        _new_batch(db, experiment, command.arm)
    elif experiment.design == "split":
        raise DomainError("A split brew needs both fermenters filled on the same brew day.")
    else:
        batch = _batch_in(
            db, user, command.batch_id, getattr(experiment, f"{command.arm}_version_id")
        )
        if batch.id in (experiment.control_batch_id, experiment.variant_batch_id):
            raise DomainError("That batch is already the other side of this experiment.")
        setattr(experiment, f"{command.arm}_batch_id", batch.id)
        experiment.change = {
            **experiment.change,
            "linked": [*experiment.change.get("linked", []), str(batch.id)],
        }
    db.commit()
    return experiment_detail(db, user, experiment.id)


def _untouched(db: Session, batch: LabBatch) -> bool:
    if batch.brew_day or batch.og or batch.fg or batch.packaged_on or batch.brew_date:
        return False
    if stages(db, [batch])[batch.id] != "brewing":
        return False
    return not any(
        db.scalar(select(model.id).where(model.batch_id == batch.id).limit(1))
        for model in (Tasting, QaPanel)
    )


def delete_experiment(db: Session, user: User, experiment_id: uuid.UUID) -> None:
    """Remove the plan. Batches and versions that were used stay; ones it made that were
    never started go with it."""
    experiment = _owned(db, user, experiment_id)
    batches = [
        db.get(LabBatch, batch_id)
        for batch_id in (experiment.variant_batch_id, experiment.control_batch_id)
        if batch_id and str(batch_id) not in experiment.change.get("linked", [])
    ]
    made_version = experiment.change["kind"] not in ("process", "version")
    variant_id = experiment.variant_version_id
    audit(db, user.id, "EXPERIMENT_DELETED", "Experiment", experiment.id, {"t": experiment.title})
    db.delete(experiment)
    db.flush()
    for batch in batches:
        shared = db.scalar(
            select(Experiment.id).where(
                or_(
                    Experiment.control_batch_id == batch.id, Experiment.variant_batch_id == batch.id
                )
            )
        )
        if not shared and _untouched(db, batch):
            db.delete(batch)
            db.flush()
    if made_version and not _brewed_counts(db, [variant_id])[variant_id]:
        _delete_version_rows(db, variant_id)
    db.commit()


# ---------- reading the result ----------


def _dec(value) -> Decimal | None:
    return None if value in (None, "") else Decimal(str(value))


def _planned(db: Session, version: RecipeVersion) -> dict[str, Decimal | None]:
    view = process_view(db, version)
    rests = [s for s in view["mash"]["steps"] if s["temperature_c"] is not None]
    converting = [s for s in rests if 60 <= Decimal(s["temperature_c"]) < 74] or rests
    main = max(converting, key=lambda s: s["minutes"] or 0) if converting else None
    ferment = [
        _dec(s.get("temperature_c")) for s in (view["fermentation"] or {}).get("steps") or []
    ]
    ferment = [t for t in ferment if t is not None]
    return {
        "og": _dec((version.calculation_outputs or {}).get("og")),
        "mash_temperature_c": _dec(main["temperature_c"]) if main else None,
        "mash_ph": version.target_mash_ph,
        "pitch_temperature_c": ferment[0] if ferment else None,
        "max_temperature_c": max(ferment) if ferment else None,
    }


def fair_checks(
    control: dict, variant: dict, planned: tuple[dict, dict], recipe_changes: int, split: bool
) -> list[dict]:
    """Was the change the only difference? Measured differences are judged against the
    difference the recipes plan, so a mash test is checked for hitting both temperatures."""
    checks = [
        {
            "key": "changes",
            "status": "ok" if recipe_changes <= 1 else "warn",
            "control": None,
            "variant": None,
            "count": recipe_changes,
        }
    ]
    for key, band in BANDS.items():
        a, b = _dec(control.get(key)), _dec(variant.get(key))
        if a is None or b is None:
            status = "missing"
        else:
            plan_a, plan_b = planned[0][key], planned[1][key]
            expected = plan_b - plan_a if plan_a is not None and plan_b is not None else 0
            status = "ok" if abs((b - a) - expected) <= band else "warn"
        checks.append({"key": key, "status": status, "control": a, "variant": b})
    packed = [side.get("packaged_on") for side in (control, variant)]
    checks.append(
        {
            "key": "packaged_on",
            "status": "missing"
            if None in packed
            else "ok"
            if abs((packed[1] - packed[0]).days) <= PACKAGED_APART_DAYS
            else "warn",
            "control": packed[0],
            "variant": packed[1],
        }
    )
    if split:  # one wort, so there is nothing to check before the fermenter
        same = ("og", "mash_temperature_c", "mash_ph")
        checks = [check for check in checks if check["key"] not in same]
    return checks


def blind_result(db: Session, experiment: Experiment) -> dict:
    """All triangle tests between the two batches, added together."""
    pair = {str(experiment.control_batch_id), str(experiment.variant_batch_id)}
    total = {"tasters": 0, "correct": 0, "control": 0, "variant": 0, "none": 0}
    ids: list[uuid.UUID] = []
    if "None" not in pair:
        for panel in db.scalars(
            select(QaPanel).where(
                QaPanel.kind == "triangle",
                QaPanel.batch_id.in_([experiment.control_batch_id, experiment.variant_batch_id]),
            )
        ):
            if {str(panel.batch_id), str((panel.setup or {}).get("compare_batch_id"))} != pair:
                continue
            ids.append(panel.id)
            answers = list(db.scalars(select(QaResponse).where(QaResponse.panel_id == panel.id)))
            votes = preferences(panel, answers)
            a_is_control = panel.batch_id == experiment.control_batch_id
            total["tasters"] += len(answers)
            total["correct"] += sum(1 for answer in answers if answer.correct)
            total["control"] += votes["A" if a_is_control else "B"]
            total["variant"] += votes["B" if a_is_control else "A"]
            total["none"] += votes["none"]
    odds = triangle_odds(total["tasters"])
    if total["tasters"] == 0:
        result = "waiting"
    elif odds["needed"] is None:
        result = "too_few"
    else:
        result = "different" if total["correct"] >= odds["needed"] else "same"
    return {
        **total,
        "needed": odds["needed"],
        "chance_percent": odds["chance_percent"],
        "result": result,
        "panel_ids": ids,
    }


def _better(blind: dict, control: dict, variant: dict) -> tuple[str | None, str]:
    """Which beer came out ahead, with the evidence in words. Preferences first (blind, and
    from people who could tell the beers apart), then scoresheets."""
    likes = blind["control"] + blind["variant"]
    if likes >= 3:
        ahead = "variant" if blind["variant"] > blind["control"] else "control"
        votes = blind[ahead]
        if votes * 3 >= likes * 2:
            name = "the changed beer" if ahead == "variant" else "the original"
            return ahead, f"{votes} of the {likes} who had a favorite liked {name} better."
        return None, f"Favorites were split, {blind['control']} for the original and " + (
            f"{blind['variant']} for the changed beer."
        )
    a, b = control.get("average_score"), variant.get("average_score")
    if a is not None and b is not None:
        scores = f"The original scored {a:g} and the changed beer {b:g} out of 50."
        if abs(b - a) >= 3:
            return ("variant" if b > a else "control"), scores
        return None, scores + " That is too close to call."
    return None, "Nobody has said yet which one they liked better."


def verdict(blind: dict, control: dict, variant: dict, checks: list[dict], split: bool) -> dict:
    """Plain words for the brewer, and a suggested decision (or None)."""
    caveats = []
    if any(check["status"] == "warn" for check in checks):
        caveats.append(
            "The batches differed in more than the change. Look at the fair test list first."
        )
    if not split:
        caveats.append(
            "Two brew days are never identical, so part of any difference can come from the day."
        )
    n, right, needed = blind["tasters"], blind["correct"], blind["needed"]
    result = blind["result"]
    if result == "waiting":
        return {"headline": "Not tasted blind yet", "text": "", "suggestion": None, "caveats": []}
    if result == "too_few":
        return {
            "headline": "Too few tasters",
            "text": f"{right} of {n} found the odd cup. It takes at least 3 answers.",
            "suggestion": None,
            "caveats": [],
        }
    count = f"{right} of {n} found the odd cup; it takes {needed} to rule out luck."
    if result == "different":
        ahead, words = _better(blind, control, variant)
        headline = "People can taste the change"
        if ahead:
            headline += ", and " + ("it's better" if ahead == "variant" else "the original is")
            if ahead == "control":
                headline += " better"
        suggestion = {"variant": "use_change", "control": "keep_original"}.get(ahead)
        return {
            "headline": headline,
            "text": f"{count} {words}",
            "suggestion": suggestion,
            "caveats": caveats,
        }
    weak = blind["chance_percent"] < WEAK_TEST_PERCENT
    odds = (
        f"With {n} tasters, a difference that half of people can taste shows up "
        f"{blind['chance_percent']}% of the time"
    )
    return {
        "headline": "Not settled" if weak else "No difference people could taste",
        "text": f"{count} {odds}"
        + (
            ", so this doesn't prove the beers are the same. Add more tasters."
            if weak
            else ". The change is probably not worth extra cost or work."
        ),
        "suggestion": "repeat" if weak else "keep_original",
        "caveats": caveats,
    }


# ---------- views ----------


def _started(batch: LabBatch, stage: str) -> bool:
    return bool(stage != "brewing" or batch.og or (batch.brew_day or {}).get("done"))


def _status(experiment: Experiment, batches: dict, stage_of: dict) -> str:
    if experiment.decision:
        return "decided"
    pair = [batches.get(experiment.control_batch_id), batches.get(experiment.variant_batch_id)]
    known = [batch for batch in pair if batch is not None]
    if len(known) == 2 and all(batch.packaged_on for batch in known):
        return "tasting"
    if any(_started(batch, stage_of[batch.id]) for batch in known):
        return "brewing"
    return "planned"


def _views(db: Session, experiments: list[Experiment]) -> list[dict]:
    batch_ids = {
        batch_id
        for e in experiments
        for batch_id in (e.control_batch_id, e.variant_batch_id)
        if batch_id
    }
    batches = {b.id: b for b in db.scalars(select(LabBatch).where(LabBatch.id.in_(batch_ids)))}
    stage_of = stages(db, list(batches.values()))
    versions = {
        version.id: (version, name)
        for version, name in db.execute(
            select(RecipeVersion, Recipe.name)
            .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
            .where(
                RecipeVersion.id.in_(
                    {v for e in experiments for v in (e.control_version_id, e.variant_version_id)}
                )
            )
        )
    }

    def side(e: Experiment, arm: str) -> dict:
        version, _name = versions[getattr(e, f"{arm}_version_id")]
        batch = batches.get(getattr(e, f"{arm}_batch_id"))
        return {
            "version_id": version.id,
            "version_number": version.version_number,
            "batch": None
            if batch is None
            else {
                "id": batch.id,
                "label": batch.label,
                "stage": stage_of[batch.id],
                "started": _started(batch, stage_of[batch.id]),
                "brew_date": batch.brew_date,
                "packaged_on": batch.packaged_on,
                "fermenter": batch.fermenter,
            },
        }

    out = []
    for e in experiments:
        control = versions[e.control_version_id]
        out.append(
            {
                "id": e.id,
                "title": e.title,
                "expectation": e.expectation,
                "change": e.change,
                "design": e.design,
                "planned_tasters": e.planned_tasters,
                "created_at": e.created_at,
                "recipe_id": control[0].recipe_id,
                "recipe_name": control[1],
                "status": _status(e, batches, stage_of),
                "control": side(e, "control"),
                "variant": side(e, "variant"),
                "blind": blind_result(db, e),
                "decision": e.decision,
                "conclusion": e.conclusion,
                "decided_on": e.decided_on,
            }
        )
    return out


def list_experiments(db: Session, user: User, batch_id: uuid.UUID | None = None) -> list[dict]:
    query = select(Experiment).where(Experiment.owner_id == user.id)
    if batch_id:
        query = query.where(
            or_(Experiment.control_batch_id == batch_id, Experiment.variant_batch_id == batch_id)
        )
    return _views(db, list(db.scalars(query.order_by(Experiment.created_at.desc()))))


def _fermenter_plan(db: Session, version_id: uuid.UUID) -> list[str]:
    """What goes in one fermenter of a split brew: half of each addition after the boil."""
    rows = db.execute(
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.recipe_version_id == version_id)
        .order_by(RecipeIngredient.use_stage.desc(), RecipeIngredient.amount.desc())
    ).tuples()
    return [
        f"{_amount(line.amount * HALF, line.unit, item.category)} {item.name} ({_when(line)})"
        for line, item in rows
        if in_fermenter(line.use_stage)
    ]


def experiment_detail(db: Session, user: User, experiment_id: uuid.UUID) -> dict:
    experiment = _owned(db, user, experiment_id)
    view = _views(db, [experiment])[0]
    control = db.get(RecipeVersion, experiment.control_version_id)
    variant = db.get(RecipeVersion, experiment.variant_version_id)
    changes = [] if control.id == variant.id else version_changes(db, control, variant)
    # A change made here is one change even when it reads as "removed" plus "added".
    counted = 1
    if experiment.change["kind"] == "version":
        counted = sum(1 for change in changes if change["area"] != "numbers")
    split = experiment.design == "split"
    results = checks = None
    if experiment.control_batch_id and experiment.variant_batch_id:
        results = {
            arm: batch_result(db, db.get(LabBatch, getattr(experiment, f"{arm}_batch_id")))
            for arm in ("control", "variant")
        }
        checks = fair_checks(
            results["control"],
            results["variant"],
            (_planned(db, control), _planned(db, variant)),
            counted,
            split,
        )
    newest = _newest(db, control.recipe_id)
    panel_ids = view["blind"]["panel_ids"]
    return {
        **view,
        "recipe_changes": changes,
        "fermenter_plan": {
            "control": _fermenter_plan(db, control.id),
            "variant": _fermenter_plan(db, variant.id),
        }
        if split
        else None,
        "results": results,
        "checks": checks,
        "verdict": None
        if results is None
        else verdict(view["blind"], results["control"], results["variant"], checks, split),
        "panels": [
            panel
            for panel in list_panels(db, user, experiment.control_batch_id)
            + list_panels(db, user, experiment.variant_batch_id)
            if panel["id"] in panel_ids
        ]
        if panel_ids
        else [],
        "newest_version_id": newest,
        "current": _current_side(experiment, newest),
    }


def _current_side(experiment: Experiment, newest: uuid.UUID) -> str | None:
    """Which of the two beers the recipe's newest version is, if either."""
    if newest == experiment.result_version_id:
        return experiment.change.get("restored")
    for arm in ("control", "variant"):
        if newest == getattr(experiment, f"{arm}_version_id"):
            return arm
    return None


def update_experiment(db: Session, user: User, experiment_id: uuid.UUID, command) -> dict:
    experiment = _owned(db, user, experiment_id)
    sent = command.model_fields_set
    if "title" in sent and command.title:
        experiment.title = command.title.strip()[:160]
    for field in ("expectation", "conclusion"):
        if field in sent:
            setattr(experiment, field, (getattr(command, field) or "").strip() or None)
    if "planned_tasters" in sent and command.planned_tasters:
        experiment.planned_tasters = command.planned_tasters
    if "decision" in sent:
        experiment.decision = command.decision
        experiment.decided_on = command.decided_on or date.today() if command.decision else None
        arm = {"keep_original": "control", "use_change": "variant"}.get(command.decision or "")
        if command.make_current and arm:
            chosen = db.get(RecipeVersion, getattr(experiment, f"{arm}_version_id"))
            if _current_side(experiment, _newest(db, chosen.recipe_id)) != arm:
                version = _copy(db, chosen)
                version.change_note = (
                    f"Same as v{chosen.version_number}, chosen by experiment: {experiment.title}"
                )
                db.flush()
                experiment.result_version_id = version.id
                experiment.change = {**experiment.change, "restored": arm}
        audit(
            db,
            user.id,
            "EXPERIMENT_DECIDED",
            "Experiment",
            experiment.id,
            {"decision": command.decision},
        )
    db.commit()
    return experiment_detail(db, user, experiment.id)
