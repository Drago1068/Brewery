"""Which lessons fit what is on screen: a recipe being designed, or a batch at some step.

Plain rules over the recipe's own numbers and ingredients. Each says why it was picked, so a
suggestion reads "Your dry hop can restart fermentation" and not just "Related lesson".
"""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.academy import Course, Progress, _brief
from brewing_api.application.auth import SignedIn
from brewing_api.application.fermentation import stage as batch_stage
from brewing_api.application.lab import _owned_batch
from brewing_api.application.recipe_process import process_view
from brewing_api.application.recipes import get_owned_version
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.lab.models import LabReading, Tasting
from brewing_api.domain.recipes.models import RecipeIngredient, RecipeVersion

LIMIT = 4
STEPS = ("design", "starter", "water", "mash", "boil", "ferment", "package", "results")
# Where a batch is when the page doesn't say which step it shows.
STEP_OF_STAGE = {
    "brewing": "mash",
    "fermenting": "ferment",
    "finished": "package",
    "packaged": "results",
}


@dataclass
class Facts:
    og: float | None = None
    abv: float | None = None
    srm: float | None = None
    ibu: float | None = None
    style: str = ""
    # (category, name, use stage, grams or other amount)
    lines: list[tuple[str, str, str, float]] = field(default_factory=list)
    water_target: bool = False
    ferment_c: float | None = None
    # Only a brewed batch has these.
    og_miss: float = 0
    fg_miss: float = 0
    off_flavors: tuple[str, ...] = ()

    def uses(self, category: str, *stages: str) -> bool:
        return any(c == category and (not stages or s in stages) for c, _, s, _ in self.lines)

    def named(self, *words: str) -> bool:
        return any(w in name.lower() for _, name, _, _ in self.lines for w in words)

    def grist_share(self, *words: str) -> float:
        grain = [(n.lower(), a) for c, n, _, a in self.lines if c == "FERMENTABLE"]
        total = sum(a for _, a in grain)
        return sum(a for n, a in grain if any(w in n for w in words)) / total if total else 0

    def is_style(self, *words: str) -> bool:
        return any(w in self.style.lower() for w in words)

    @property
    def lager(self) -> bool:
        cool = self.ferment_c is not None and self.ferment_c <= 14
        ferments_lager = self.is_style("lager", "pils", "helles", "bock", "märzen", "festbier")
        return ferments_lager or (cool and self.uses("YEAST")) or self.named("lager yeast", "34/70")

    @property
    def hoppy(self) -> bool:
        return self.is_style("ipa", "pale ale", "hazy", "neipa")


Rule = tuple[str, tuple[str, ...], Callable[[Facts], bool], str]

# Lesson, the steps it helps with, when it applies, and why. Most specific first.
RULES: tuple[Rule, ...] = (
    (
        "ferm-stall",
        ("ferment", "package", "results"),
        lambda f: f.fg_miss >= 4,
        "This batch finished higher than planned",
    ),
    (
        "process-math",
        ("ferment", "package", "results"),
        lambda f: abs(f.og_miss) >= 4,
        "This batch missed its planned OG",
    ),
    ("mash-mill", ("results",), lambda f: f.og_miss <= -4, "A low OG often starts at the mill"),
    (
        "new-thiols",
        ("design", "mash", "ferment"),
        lambda f: f.named("thiol", "cosmic punch", "phantasm", "star party", "helio gazer"),
        "This recipe uses thiol yeast or a thiol ingredient",
    ),
    (
        "new-hop-products",
        ("design", "boil", "ferment"),
        lambda f: f.named("cryo", "lupomax", "incognito", "spectrum", "abstrax", "hop extract"),
        "This recipe uses a concentrated hop product",
    ),
    (
        "new-na",
        ("design", "mash", "ferment", "package"),
        lambda f: f.abv is not None and 0 < f.abv <= 2,
        "Very low alcohol needs extra food-safety care",
    ),
    (
        "new-enzymes",
        ("design", "ferment"),
        lambda f: f.named("aldc", "glucoamylase", "amylase", "clarity ferm", "brewers clarex"),
        "This recipe adds an enzyme",
    ),
    (
        "new-lagers",
        ("design",),
        lambda f: f.is_style("cold ipa", "west coast pils", "italian pils"),
        "Your style is a modern lager hybrid",
    ),
    (
        "hops-dry",
        ("design", "ferment", "package"),
        lambda f: f.uses("HOP", "DRY_HOP"),
        "Dry hops can restart fermentation and bring in oxygen",
    ),
    (
        "ferm-lager",
        ("design", "ferment"),
        lambda f: f.lager,
        "This beer ferments cool, like a lager",
    ),
    (
        "yeast-pitch",
        ("design", "starter", "ferment"),
        lambda f: f.og is not None and f.og >= 1.070,
        "Your OG is above 1.070, so the pitch matters more",
    ),
    ("yeast-pitch", ("starter",), lambda f: f.lager, "Lagers need about twice the yeast"),
    (
        "boil-whirlpool",
        ("design", "boil"),
        lambda f: f.uses("HOP", "WHIRLPOOL"),
        "This recipe has whirlpool hops",
    ),
    (
        "design-hoppy",
        ("design",),
        lambda f: f.hoppy,
        "Your style is hop-forward",
    ),
    (
        "malt-specialty",
        ("design", "mash"),
        lambda f: f.grist_share("oat", "wheat", "rye", "flaked", "rice", "corn") >= 0.2,
        "At least a fifth of the grist is wheat, oats, rye or another adjunct",
    ),
    (
        "mash-lauter",
        ("mash",),
        lambda f: f.grist_share("oat", "wheat", "rye", "flaked") >= 0.2,
        "Huskless grain slows the runoff",
    ),
    (
        "water-ph",
        ("design", "water", "mash"),
        lambda f: f.srm is not None and (f.srm >= 25 or f.srm <= 4),
        "Very pale and very dark grists pull the mash pH off target",
    ),
    (
        "water-adjust",
        ("design", "water"),
        lambda f: bool(f.lines) and not f.water_target,
        "This recipe has no water target yet",
    ),
    (
        "quality-oxygen",
        ("package",),
        lambda f: f.hoppy or f.uses("HOP", "DRY_HOP"),
        "Hoppy beer loses its aroma fastest when it meets oxygen",
    ),
    (
        "design-balance",
        ("design",),
        lambda f: bool(f.og and f.ibu and f.og > 1),
        "Check the bitterness against the gravity",
    ),
    # What anyone at this step can use, whatever the beer.
    ("design-target", ("design",), lambda f: True, "A good first step for any recipe"),
    ("yeast-reuse", ("starter",), lambda f: True, "For this step"),
    ("yeast-pitch", ("starter",), lambda f: True, "For this step"),
    ("water-adjust", ("water",), lambda f: True, "For this step"),
    ("water-ph", ("water",), lambda f: True, "For this step"),
    ("water-ions", ("water",), lambda f: True, "For this step"),
    ("mash-enzymes", ("mash",), lambda f: True, "For this step"),
    ("mash-lauter", ("mash",), lambda f: True, "For this step"),
    ("process-measure", ("mash",), lambda f: True, "For the readings you take today"),
    ("boil-why", ("boil",), lambda f: True, "For this step"),
    ("boil-chill", ("boil",), lambda f: True, "For this step"),
    ("hygiene-sanitize", ("boil", "package"), lambda f: True, "Before anything touches cold wort"),
    ("ferm-stages", ("ferment",), lambda f: True, "For this step"),
    ("ferm-control", ("ferment",), lambda f: True, "For this step"),
    ("finish-package", ("package",), lambda f: True, "For this step"),
    ("finish-carb", ("package",), lambda f: True, "For this step"),
    ("sensory-taste", ("results",), lambda f: True, "For tasting this batch"),
    ("improve-troubleshoot", ("results",), lambda f: True, "For deciding what to change next"),
)

# The lesson that covers each off-flavor; the rest are in the overview lesson.
FAULT_LESSON = {
    "acetaldehyde": "ferm-stages",
    "alcoholic": "ferm-control",
    "astringent": "mash-lauter",
    "diacetyl": "ferm-stages",
    "dms": "boil-why",
    "estery": "ferm-control",
    "grassy": "hops-dry",
    "musty": "hygiene-bugs",
    "oxidized": "quality-oxygen",
    "phenolic": "hygiene-bugs",
    "solvent": "ferm-control",
    "sour_acidic": "hygiene-bugs",
    "sulfur": "ferm-lager",
    "yeasty": "finish-clear",
}


def pick(facts: Facts, step: str) -> list[tuple[str, str]]:
    """(lesson id, why) for this step, at most four."""
    found: dict[str, str] = {}
    if step == "results":
        for flavor in facts.off_flavors:
            name = "DMS" if flavor == "dms" else flavor.replace("_", " ")
            found.setdefault(
                FAULT_LESSON.get(flavor, "sensory-faults"), f"A taster found {name} in this batch"
            )
    for lesson_id, steps, applies, why in RULES:
        if step in steps and lesson_id not in found and applies(facts):
            found[lesson_id] = why
    return list(found.items())[:LIMIT]


def _show(db: Session, signed_in: SignedIn, facts: Facts, step: str) -> list[dict]:
    course = Course(db, signed_in.brewery)
    progress = Progress(db, signed_in.account.id)
    return [
        {
            **_brief(course.lesson[lesson_id], progress),
            "why": why,
            "takeaways": list(course.lesson[lesson_id].takeaways),
        }
        for lesson_id, why in pick(facts, step)
    ]


def _number(value) -> float | None:
    return None if value in (None, "") else float(value)


def _primary_c(fermentation: dict | None) -> float | None:
    """Temperature of the first step; a cold crash later says nothing about the yeast."""
    steps = (fermentation or {}).get("steps") or []
    return _number(steps[0].get("temperature_c")) if steps else None


def _version_facts(db: Session, version: RecipeVersion) -> Facts:
    out = version.calculation_outputs or {}
    process = process_view(db, version)
    lines = db.execute(
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.recipe_version_id == version.id)
    ).all()
    return Facts(
        og=_number(out.get("og") or version.target_og),
        abv=_number(out.get("abv_percent_estimate") or version.target_abv_percent),
        srm=_number(out.get("color_srm_estimate") or version.target_color_srm),
        ibu=_number(out.get("ibu_estimate") or version.target_ibu),
        style=version.style_name or "",
        lines=[(i.category, i.name, line.use_stage, float(line.amount)) for line, i in lines],
        water_target=any(((process["water"] or {}).get("target") or {}).values()),
        ferment_c=_primary_c(process["fermentation"]),
    )


def for_version(db: Session, signed_in: SignedIn, version_id: uuid.UUID, step: str) -> list[dict]:
    version = get_owned_version(db, signed_in.brewery, version_id)
    return _show(db, signed_in, _version_facts(db, version), step)


def for_draft(db: Session, signed_in: SignedIn, command) -> list[dict]:
    """The recipe as it stands in the editor, before it is saved."""
    ids = {line.ingredient_id for line in command.ingredients}
    known = {
        i.id: i
        for i in db.scalars(
            select(Ingredient).where(
                Ingredient.id.in_(ids), Ingredient.owner_id == signed_in.brewery.id
            )
        )
    }
    facts = Facts(
        og=command.og,
        abv=command.abv,
        srm=command.srm,
        ibu=command.ibu,
        style=command.style_name or "",
        lines=[
            (item.category, item.name, line.use_stage, float(line.amount))
            for line in command.ingredients
            if (item := known.get(line.ingredient_id))
        ],
        water_target=command.water_target,
        ferment_c=command.ferment_c,
    )
    return _show(db, signed_in, facts, "design")


def _points(measured, planned) -> float:
    return 0 if None in (measured, planned) else (float(measured) - float(planned)) * 1000


def _off_flavors(tastings: Iterable[Tasting]) -> tuple[str, ...]:
    """Off-flavors ticked, the most often found first."""
    counts: dict[str, int] = {}
    for tasting in tastings:
        for flavor in tasting.off_flavors or []:
            counts[flavor] = counts.get(flavor, 0) + 1
    return tuple(sorted(counts, key=lambda flavor: -counts[flavor]))


def for_batch(
    db: Session, signed_in: SignedIn, batch_id: uuid.UUID, step: str | None
) -> list[dict]:
    batch = _owned_batch(db, signed_in.brewery, batch_id)
    version = db.get(RecipeVersion, batch.recipe_version_id)
    if step is None:
        logged = db.scalar(select(LabReading.id).where(LabReading.batch_id == batch.id).limit(1))
        step = STEP_OF_STAGE[batch_stage(batch, logged is not None)]
    facts = _version_facts(db, version)
    planned = version.calculation_outputs or {}
    facts.og_miss = _points(batch.og, planned.get("og") or version.target_og)
    facts.fg_miss = _points(batch.fg, planned.get("fg_estimate") or version.target_fg)
    facts.off_flavors = _off_flavors(
        db.scalars(select(Tasting).where(Tasting.batch_id == batch.id))
    )
    return _show(db, signed_in, facts, step)
