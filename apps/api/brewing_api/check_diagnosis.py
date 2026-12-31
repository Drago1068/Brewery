"""Check the AI batch diagnosis on batches where the cause is already known.

    python -m brewing_api.check_diagnosis                  # ask the AI, print the marks
    python -m brewing_api.check_diagnosis --inputs-only    # no AI: does it get the clues?
    python -m brewing_api.check_diagnosis --cases my.json  # your own batches, same format

Every case is built in a throwaway in-memory database with the app's own code, so the AI
gets exactly what it gets from the batch page and the brewery's records are never touched.
What the brewer knows about the outcome ("truth", "expect") is never sent.

The marks are a first pass on word patterns, so the whole answer is saved with --out for a
person to read. The built-in cases in data/diagnosis_cases.json are written from published
troubleshooting guides (each names its source), not from anybody's real batches.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from brewing_api.application import batch_diagnosis, brew_day_checklist, brewing_core, lab
from brewing_api.application.ai_client import get_ai_client
from brewing_api.application.errors import DomainError
from brewing_api.application.lab_readings import import_readings
from brewing_api.domain import model_registry  # noqa: F401 (registers every table)
from brewing_api.domain.identity.models import User
from brewing_api.platform.config import get_settings
from brewing_api.platform.database import Base
from brewing_api.presentation import lab_schemas, phase2_schemas

BUILT_IN = Path(__file__).parent / "data" / "diagnosis_cases.json"
UNITS = {"lb": ("g", "453.59237"), "oz": ("g", "28.349523125"), "each": ("each", "1")}
LITERS_PER_GAL = Decimal("3.785411784")


def _d(value) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _c(fahrenheit) -> Decimal | None:
    if fahrenheit is None:
        return None
    return ((Decimal(str(fahrenheit)) - 32) * 5 / 9).quantize(Decimal("0.01"))


def _liters(gallons) -> Decimal | None:
    if gallons is None:
        return None
    return (Decimal(str(gallons)) * LITERS_PER_GAL).quantize(Decimal("0.001"))


# ---------- building a case ----------


def _recipe(db: Session, user: User, recipe: dict):
    batch_liters = _liters(recipe["batch_gal"])
    equipment = brewing_core.create_equipment(
        db,
        user,
        phase2_schemas.EquipmentCreate(
            name="Case system",
            default_batch_liters=batch_liters,
            brewhouse_efficiency=_d(recipe.get("efficiency", "0.70")),
            boil_off_liters_per_hour=_liters(recipe.get("boil_off_gal_per_hour", 1.25)),
            kettle_loss_liters=_liters(0.5),
        ),
    )
    lines, known = [], {}
    for item in recipe["ingredients"]:
        unit, factor = UNITS[item["unit"]]
        if item["name"] not in known:  # the same hop can be on several lines
            known[item["name"]] = brewing_core.create_ingredient(
                db,
                user,
                phase2_schemas.IngredientCreate(
                    name=item["name"],
                    category=item["category"],
                    canonical_unit=unit,
                    attributes=item.get("attributes", {}),
                ),
            ).id
        lines.append(
            {
                "ingredient_id": known[item["name"]],
                "amount": _d(item["amount"]) * Decimal(factor),
                "unit": unit,
                "use_stage": item["use"],
                "timing_minutes": item.get("minutes"),
                "whirlpool_temperature_c": _c(item.get("whirlpool_f")),
            }
        )
    return brewing_core.create_recipe_design(
        db,
        user,
        phase2_schemas.RecipeCreateRequest(
            name=recipe["name"],
            style_name=recipe.get("style"),
            equipment_profile_id=equipment.id,
            batch_size_liters=batch_liters,
            boil_duration_minutes=recipe.get("boil_minutes", 60),
            apparent_attenuation=_d(recipe.get("attenuation", "0.77")),
            target_mash_ph=_d(recipe.get("mash_ph", "5.35")),
            ingredients=lines,
            mash_steps=[
                {"name": s["name"], "temperature_c": _c(s["temp_f"]), "minutes": s["minutes"]}
                for s in recipe["mash"]
            ],
            fermentation={
                "profile": "Planned",
                "steps": [
                    {"name": s["name"], "days": s["days"], "temperature_c": _c(s["temp_f"])}
                    for s in recipe["fermentation"]
                ],
            },
            water={"target": recipe["water"]} if recipe.get("water") else None,
            notes=recipe.get("notes"),
        ),
    )


def _batch(db: Session, user: User, version_id, batch: dict):
    brewed = date.fromisoformat(batch["brew_date"])
    created = lab.create_batch(
        db,
        user,
        lab_schemas.BatchCreate(
            recipe_version_id=version_id, label=batch.get("label", "Batch"), brew_date=brewed
        ),
    )
    pitched = datetime.combine(brewed, time(20), UTC)
    entries = {
        "og": batch.get("og"),
        "fg": batch.get("fg"),
        "fermenter_volume_liters": _liters(batch.get("fermenter_gal")),
        "mash_temperature_c": _c(batch.get("mash_temp_f")),
        "mash_ph": batch.get("mash_ph"),
        "pitch_temperature_c": _c(batch.get("pitch_temp_f")),
        "preboil_gravity": batch.get("preboil_gravity"),
        "preboil_volume_liters": _liters(batch.get("preboil_gal")),
        "postboil_volume_liters": _liters(batch.get("postboil_gal")),
    }
    brew_day_checklist.update(
        db,
        user,
        created.id,
        lab_schemas.BrewDayUpdate(
            entries={k: v for k, v in entries.items() if v is not None},
            notes={
                f"note-{i}": {"at": pitched - timedelta(hours=4 - i / 10), "text": text}
                for i, text in enumerate(batch.get("brew_day_notes", []))
            },
        ),
    )
    lab.update_batch(
        db,
        user,
        created.id,
        lab_schemas.BatchUpdate(
            **{
                key: batch[key]
                for key in ("packaged_on", "packaging", "rating", "review", "notes")
                if batch.get(key) is not None
            }
        ),
    )
    rows = [
        lab_schemas.ImportedReading(
            taken_at=pitched + timedelta(days=row[0]),
            gravity=row[1],
            temperature_c=_c(row[2]),
            comment=row[3] if len(row) > 3 else None,
        )
        for row in batch.get("readings", [])
    ]
    if rows:
        import_readings(db, user, created.id, rows)
    for tasting in batch.get("tastings", []):
        lab.add_tasting(
            db, user, created.id, lab_schemas.TastingCreate(**{"taster": "Brewer", **tasting})
        )
    return created


def build_case(case: dict, recipes: dict) -> tuple[dict, dict]:
    """The case as the app would send it: (what the AI sees, the map for its draft)."""
    recipe = case["recipe"]
    if isinstance(recipe, str):
        recipe = recipes[recipe]
    recipe = recipe | case.get("recipe_changes", {})
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    try:
        Base.metadata.create_all(engine)
        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            user = User(username="cases", password_hash="none")
            db.add(user)
            db.commit()
            design = _recipe(db, user, recipe)
            batch = _batch(db, user, design["version_id"], case["batch"])
            context, refs = batch_diagnosis.build_context(db, user, batch.id)
    finally:
        engine.dispose()
    return context, refs


# ---------- marking ----------


@dataclass
class Mark:
    case: str
    result: str  # "right", "partly", "wrong", "no clue" or "error"
    reasons: list[str]


def _finds(patterns: list[str], text: str) -> bool:
    """True when every pattern is in the text (a pattern can list alternatives with |)."""
    return all(re.search(p, text, re.IGNORECASE) for p in patterns)


def missing_clues(case: dict, context: dict) -> list[str]:
    """Clues a brewer would need for this case that the AI is not given."""
    text = json.dumps(context, default=str, ensure_ascii=False)
    return [clue for clue in case["expect"].get("clues", []) if not _finds([clue], text)]


def _direction_ok(wanted: dict, item: dict, refs: dict) -> bool:
    """Does one drafted change do what this case calls for?"""
    if wanted.get("text"):
        return _finds([wanted["text"]], f"{item['change']} {item['why']}")
    if item["kind"] != wanted["kind"] or not item["applies"]:
        return False
    if item["kind"] == "ingredient_amount":
        old = next(
            Decimal(line["amount"])
            for line in refs["lines"].values()
            if (line["ingredient_id"], line["use_stage"], line["timing_minutes"])
            == (item["ingredient_id"], item["use_stage"], item["timing_minutes"])
        )
        change = Decimal(item["amount"]) - old
    elif item["kind"] == "ingredient_time":
        change = Decimal(item["minutes"]) - Decimal(item["timing_minutes"] or 0)
    else:
        return True
    return change > 0 if wanted.get("direction") == "up" else change < 0


def mark(case: dict, answer: batch_diagnosis.Diagnosis, refs: dict) -> Mark:
    expect, bad, soft = case["expect"], [], []
    # The first two findings are what a brewer acts on.
    causes = [f"{f.observed} {f.likely_cause}" for f in answer.findings[:2]]
    if expect.get("cause") and not any(_finds(expect["cause"], cause) for cause in causes):
        everywhere = " ".join(
            [answer.summary, *(f"{f.observed} {f.likely_cause}" for f in answer.findings)]
        )
        if _finds(expect["cause"], everywhere):
            soft.append("named the real cause, but not among its first two findings")
        else:
            bad.append("did not name the real cause")
    for finding in answer.findings:
        for pattern in expect.get("not_cause", []):
            if finding.confidence != "low" and _finds([pattern], finding.likely_cause):
                soft.append(f"also blamed something the record rules out: {finding.likely_cause}")
                break
    draft = batch_diagnosis.resolve_draft(answer.next_version, refs)
    wanted = expect.get("changes", [])
    if wanted and not any(_direction_ok(w, item, refs) for w in wanted for item in draft):
        soft.append("the drafted next version does not fix the cause")
    if "most_changes" in expect and len(draft) > expect["most_changes"]:
        soft.append(f"drafted {len(draft)} changes; this batch calls for little or none")
    highest = expect.get("highest_confidence")
    if highest:
        order = ["low", "medium", "high"]
        for finding in answer.findings:
            if finding.topic != "record" and order.index(finding.confidence) > order.index(highest):
                bad.append(f"too sure for this record: {finding.likely_cause}")
    if expect.get("measure") and not _finds(
        [expect["measure"]], " ".join(answer.measure_next_time)
    ):
        soft.append("did not ask for the reading that is missing")
    return Mark(case["id"], "wrong" if bad else "partly" if soft else "right", bad + soft)


# ---------- running ----------


def load(path: Path) -> tuple[list[dict], dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["cases"], data.get("recipes", {})


def run_case(case: dict, recipes: dict, diagnoser) -> dict:
    context, refs = build_case(case, recipes)
    record = {"id": case["id"], "title": case["title"], "truth": case["truth"]}
    record["missing_clues"] = missing_clues(case, context)
    record["context"] = context
    if diagnoser is None:
        result = "no clue" if record["missing_clues"] else "ready"
        record["mark"] = {"result": result, "reasons": record["missing_clues"]}
        return record
    try:
        answer = diagnoser.diagnose(context)
    except DomainError as exc:
        record["mark"] = {"result": "error", "reasons": [str(exc)]}
        return record
    marked = mark(case, answer, refs)
    record["model"] = diagnoser.model
    record["mark"] = {"result": marked.result, "reasons": marked.reasons}
    record["answer"] = answer.model_dump()
    record["draft"] = batch_diagnosis.resolve_draft(answer.next_version, refs)
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the AI diagnosis on known batches")
    parser.add_argument("--cases", type=Path, default=BUILT_IN, help="case file (JSON)")
    parser.add_argument("--only", nargs="*", help="run only these case ids")
    parser.add_argument("--inputs-only", action="store_true", help="no AI, only check the input")
    parser.add_argument("--out", help="save every input and answer here (- prints them)")
    args = parser.parse_args(argv)

    try:
        cases, recipes = load(args.cases)
    except (OSError, ValueError, KeyError) as exc:
        print(f"Could not read the case file: {exc}", file=sys.stderr)
        return 2
    if args.only:
        cases = [case for case in cases if case["id"] in args.only]
    if not cases:
        print("No such case", file=sys.stderr)
        return 2

    def one(case: dict) -> dict:
        # A client of its own: it keeps the name of the model that answered.
        diagnoser = None
        if not args.inputs_only:
            diagnoser = batch_diagnosis.AiDiagnoser(get_ai_client(get_settings(), "The check"))
        return run_case(case, recipes, diagnoser)

    try:
        # Few at a time, so a free key's per-minute limit is not used up.
        with ThreadPoolExecutor(max_workers=3) as pool:
            records = list(pool.map(one, cases))
    except (DomainError, ValidationError, KeyError) as exc:
        print(f"Could not run the check: {exc!r}", file=sys.stderr)
        return 1

    # The marks go to stderr when the answers themselves are printed.
    report = sys.stderr if args.out == "-" else sys.stdout
    for record in records:
        print(f"{record['mark']['result'].upper():8} {record['title']}", file=report)
        for reason in record["mark"]["reasons"]:
            print(f"         - {reason}", file=report)
    good = sum(record["mark"]["result"] in ("right", "ready") for record in records)
    print(f"{good} of {len(records)} fully right", file=report)
    if args.out:
        text = json.dumps(records, indent=1, default=str, ensure_ascii=False)
        if args.out == "-":
            print(text)
        else:
            Path(args.out).write_text(text, encoding="utf-8")
    return 1 if all(record["mark"]["result"] == "error" for record in records) else 0


if __name__ == "__main__":
    sys.exit(main())
