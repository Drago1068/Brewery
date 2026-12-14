"""Save recipes read from a BeerSmith backup into the brewing record.

Each BeerSmith recipe becomes a recipe with one version. Ingredients and
equipment profiles are created once per name and reused. Importing the same
backup twice adds nothing new: a recipe is matched by BeerSmith's own record id.

BeerSmith's own targets and the brew-day readings the brewer entered are kept
on the version as the imported source record (``calculation_inputs``) so that
nothing is lost. Our own calculations are not run on import; comparing them
with BeerSmith's numbers is a separate step.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from importers.beersmith import EquipmentProfile as BsEquipment
from importers.beersmith import Recipe as BsRecipe
from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.events import audit
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.recipes.models import (
    Recipe,
    RecipeIngredient,
    RecipeProcessStep,
    RecipeVersion,
)

SOURCE = "beersmith3"
IMPORT_MODEL = "beersmith3-import-v1"

LITERS_PER_GALLON = Decimal("3.785411784")
GRAMS_PER_OUNCE = Decimal("28.349523125")
GRAMS_PER_POUND = Decimal("453.59237")
SUCROSE_PPG = Decimal("46.214")

# Misc units: (canonical unit, factor to convert the BeerSmith amount into it).
MISC_TO_CANONICAL = {
    "mg": ("g", Decimal("0.001")),
    "g": ("g", Decimal("1")),
    "oz": ("g", GRAMS_PER_OUNCE),
    "lb": ("g", GRAMS_PER_POUND),
    "kg": ("g", Decimal("1000")),
    "ml": ("L", Decimal("0.001")),
    "tsp": ("L", Decimal("0.00492892")),
    "tbsp": ("L", Decimal("0.0147868")),
    "cup": ("L", Decimal("0.236588")),
    "pt": ("L", Decimal("0.473176")),
    "qt": ("L", Decimal("0.946353")),
    "l": ("L", Decimal("1")),
    "gal": ("L", LITERS_PER_GALLON),
    "items": ("each", Decimal("1")),
}

HOP_STAGE = {
    "boil": "BOIL",
    "first_wort": "FIRST_WORT",
    "aroma": "WHIRLPOOL",
    "dry_hop": "DRY_HOP",
    "mash": "MASH",
}
MISC_STAGE = {
    "boil": "BOIL",
    "mash": "MASH",
    "sparge": "MASH",
    "primary": "FERMENTATION",
    "secondary": "FERMENTATION",
    "bottling": "PACKAGING",
}
WATER_SALTS = (
    "gypsum",
    "calcium chloride",
    "epsom",
    "baking soda",
    "chalk",
    "salt",
    "lactic",
    "phosphoric",
    "acid",
    "campden",
)


@dataclass
class ImportReport:
    recipes_imported: int = 0
    recipes_already_present: int = 0
    recipes_skipped: list[str] = field(default_factory=list)
    equipment_created: int = 0
    ingredients_created: int = 0
    recipes_with_measurements: int = 0
    warnings: list[str] = field(default_factory=list)


def _q(value: Decimal, places: str) -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def _f_to_c(value: Decimal) -> Decimal:
    return (value - Decimal("32")) * Decimal("5") / Decimal("9")


def _gal_to_l(value: Decimal | None) -> Decimal:
    return Decimal("0") if value is None else value * LITERS_PER_GALLON


def _s(value: Decimal | None) -> str | None:
    return None if value is None else format(value.normalize(), "f")


def source_key(bs: BsRecipe) -> str:
    """BeerSmith's record id when it has one; recipes never saved in BeerSmith carry 0,
    so those are identified by their content instead."""
    if bs.source_id and bs.source_id != "0":
        return f"permid:{bs.source_id}"
    parts = [bs.folder or "", bs.name, bs.brew_date or ""]
    parts += [f"{f.name}:{_s(f.amount_lb)}" for f in bs.fermentables]
    parts += [f"{h.name}:{_s(h.amount_oz)}:{h.use}:{_s(h.time_min)}" for h in bs.hops]
    parts += [y.name for y in bs.yeasts]
    return "content:" + hashlib.sha256("|".join(parts).encode()).hexdigest()[:24]


class _Importer:
    def __init__(self, db: Session, user: User, report: ImportReport) -> None:
        self.db = db
        self.user = user
        self.report = report
        self.equipment = {
            e.name: e
            for e in db.scalars(
                select(EquipmentProfile).where(EquipmentProfile.owner_id == user.id)
            )
        }
        self.ingredients = {
            i.name: i for i in db.scalars(select(Ingredient).where(Ingredient.owner_id == user.id))
        }
        self.imported_ids = set()
        rows = db.execute(
            select(RecipeVersion.calculation_inputs)
            .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
            .where(Recipe.owner_id == user.id)
        )
        for (inputs,) in rows:
            if isinstance(inputs, dict) and inputs.get("source") == SOURCE:
                self.imported_ids.add(inputs.get("source_id"))

    def equipment_for(self, bs: BsEquipment | None) -> EquipmentProfile | None:
        if bs is None or bs.batch_volume_gal is None or bs.batch_volume_gal <= 0:
            return None
        name = bs.name[:160]
        if name in self.equipment:
            return self.equipment[name]
        efficiency = (bs.efficiency_pct or Decimal("72")) / Decimal("100")
        if not Decimal("0") < efficiency <= Decimal("1"):
            efficiency = Decimal("0.72")
        profile = EquipmentProfile(
            owner_id=self.user.id,
            name=name,
            description="Imported from BeerSmith",
            default_batch_liters=_q(_gal_to_l(bs.batch_volume_gal), "0.001"),
            preferred_volume_unit="gal",
            preferred_temperature_unit="degF",
            brewhouse_efficiency=_q(efficiency, "0.00001"),
            boil_off_liters_per_hour=_q(_gal_to_l(bs.boil_off_gal_per_hr), "0.001"),
            kettle_loss_liters=_q(_gal_to_l(bs.trub_loss_gal), "0.001"),
            mash_tun_deadspace_liters=_q(_gal_to_l(bs.mash_tun_deadspace_gal), "0.001"),
            fermenter_loss_liters=_q(_gal_to_l(bs.fermenter_loss_gal), "0.001"),
            packaging_loss_liters=Decimal("0"),
            grain_absorption_liters_per_kg=Decimal("0.8"),
            hop_absorption_liters_per_kg=Decimal("8.0"),
        )
        self.db.add(profile)
        self.db.flush()
        self.equipment[name] = profile
        self.report.equipment_created += 1
        return profile

    def ingredient(
        self, name: str, category: str, unit: str, attributes: dict, manufacturer: str | None
    ) -> Ingredient:
        name = name.strip()[:180] or "Unnamed"
        existing = self.ingredients.get(name)
        if existing is not None and existing.canonical_unit == unit:
            return existing
        if existing is not None:
            # Same name measured differently elsewhere (e.g. lactic acid by weight and volume).
            name = f"{name[:170]} [{unit}]"
            existing = self.ingredients.get(name)
            if existing is not None:
                return existing
        ingredient = Ingredient(
            owner_id=self.user.id,
            name=name,
            category=category,
            manufacturer=manufacturer,
            canonical_unit=unit,
            attributes=attributes,
            notes="Imported from BeerSmith",
        )
        self.db.add(ingredient)
        self.db.flush()
        self.ingredients[name] = ingredient
        self.report.ingredients_created += 1
        return ingredient

    def lines(self, bs: BsRecipe) -> list[RecipeIngredient]:
        lines: list[RecipeIngredient] = []
        for f in bs.fermentables:
            if not f.amount_lb or f.amount_lb <= 0:
                continue
            ppg = (f.yield_pct or Decimal("0")) * SUCROSE_PPG / Decimal("100")
            attributes = {"color_lovibond": _s(f.color_lovibond), "yield_percent": _s(f.yield_pct)}
            if Decimal("1") <= ppg <= Decimal("60"):
                category = "FERMENTABLE"
                attributes["potential_ppg"] = _s(_q(ppg, "0.01"))
            else:
                category = "ADJUNCT"
            ing = self.ingredient(f.name, category, "g", attributes, None)
            lines.append(
                RecipeIngredient(
                    ingredient_id=ing.id,
                    amount=_q(f.amount_lb * GRAMS_PER_POUND, "0.0001"),
                    unit="g",
                    use_stage="MASH" if f.type == "grain" else "BOIL",
                )
            )
        for h in bs.hops:
            if not h.amount_oz or h.amount_oz <= 0:
                continue
            alpha = h.alpha_pct if h.alpha_pct is not None else Decimal("0")
            ing = self.ingredient(
                h.name, "HOP", "g", {"alpha_acid_percent": _s(alpha), "form": h.form}, None
            )
            stage = HOP_STAGE.get(h.use, "BOIL")
            timing = h.time_min
            if stage == "DRY_HOP":
                timing = (h.dry_hop_days or Decimal("0")) * Decimal("1440")
            note = f"alpha {_s(alpha)}%"
            if h.whirlpool_temp_f is not None:
                note += f", whirlpool {_s(h.whirlpool_temp_f)} F"
            lines.append(
                RecipeIngredient(
                    ingredient_id=ing.id,
                    amount=_q(h.amount_oz * GRAMS_PER_OUNCE, "0.0001"),
                    unit="g",
                    use_stage=stage,
                    timing_minutes=None if timing is None else min(int(timing), 10080),
                    notes=note,
                )
            )
        for y in bs.yeasts:
            label = " ".join(p for p in (y.lab, y.product_id, y.name) if p) or "Yeast"
            ing = self.ingredient(
                label,
                "YEAST",
                "each",
                {
                    "min_attenuation_percent": _s(y.min_attenuation_pct),
                    "max_attenuation_percent": _s(y.max_attenuation_pct),
                },
                y.lab,
            )
            amount = y.amount if y.amount and y.amount > 0 else Decimal("1")
            lines.append(
                RecipeIngredient(
                    ingredient_id=ing.id,
                    amount=_q(amount, "0.0001"),
                    unit="each",
                    use_stage="FERMENTATION",
                )
            )
        for m in bs.miscs:
            if not m.amount or m.amount <= 0:
                continue
            conversion = MISC_TO_CANONICAL.get(m.units or "")
            if conversion is None:
                self.report.warnings.append(
                    f"{bs.name}: skipped {m.name}, unknown BeerSmith unit code {m.units_code}"
                )
                continue
            unit, factor = conversion
            lower = m.name.lower()
            category = "WATER_ADDITION" if any(k in lower for k in WATER_SALTS) else "MISCELLANEOUS"
            ing = self.ingredient(m.name, category, unit, {}, None)
            lines.append(
                RecipeIngredient(
                    ingredient_id=ing.id,
                    amount=_q(m.amount * factor, "0.0001"),
                    unit=unit,
                    use_stage=MISC_STAGE.get(m.use, "MISCELLANEOUS"),
                    notes=f"BeerSmith: {_s(m.amount)} {m.units}",
                )
            )
        return [line for line in lines if line.amount > 0]

    def recipe(self, bs: BsRecipe) -> None:
        source_id = source_key(bs)
        if source_id in self.imported_ids:
            self.report.recipes_already_present += 1
            return
        if not bs.name.strip():
            self.report.recipes_skipped.append(f"(no name, record {source_id})")
            return
        lines = self.lines(bs)
        if not lines:
            self.report.recipes_skipped.append(f"{bs.name} (no ingredients)")
            return
        equipment = self.equipment_for(bs.equipment)
        first_step = bs.mash_steps[0] if bs.mash_steps else None
        mash_temp_f = first_step.temp_f if first_step and first_step.temp_f else Decimal("152")
        mash_minutes = sum(int(s.time_min or 0) for s in bs.mash_steps) or 60
        target_og = bs.target_og if bs.target_og and bs.target_og > 1 else None
        mash_ph = bs.target_mash_ph if bs.target_mash_ph and bs.target_mash_ph > 0 else None
        measured = {k: _s(v) for k, v in vars(bs.measured).items() if v is not None}
        if measured:
            self.report.recipes_with_measurements += 1
        source = {
            "source": SOURCE,
            "source_id": source_id,
            "folder": bs.folder,
            "brew_date": bs.brew_date,
            "brewer": bs.brewer,
            "style_guide": bs.style_guide,
            "mash_profile": bs.mash_profile,
            "rating": _s(bs.rating),
            "beersmith_targets": {
                "og": _s(bs.target_og),
                "mash_ph": _s(bs.target_mash_ph),
                "efficiency_percent": _s(bs.equipment.efficiency_pct) if bs.equipment else None,
            },
            "waters": [{"name": w.name, "gallons": _s(w.amount_gal)} for w in bs.waters if w.name],
            "measured": measured,
        }
        recipe = Recipe(owner_id=self.user.id, name=bs.name.strip()[:160])
        self.db.add(recipe)
        self.db.flush()
        batch_l = (
            _q(_gal_to_l(bs.equipment.batch_volume_gal), "0.001")
            if bs.equipment and bs.equipment.batch_volume_gal
            else None
        )
        version = RecipeVersion(
            recipe_id=recipe.id,
            version_number=1,
            target_mash_temperature=_q(mash_temp_f, "0.01"),
            mash_temperature_unit="degF",
            target_mash_ph=_q(mash_ph or Decimal("5.40"), "0.01"),
            mash_ph_tolerance=Decimal("0.10"),
            target_mash_gravity=_q(target_og or Decimal("1.050"), "0.001"),
            mash_gravity_tolerance=Decimal("0.003"),
            planned_mash_duration_minutes=mash_minutes,
            equipment_profile_id=equipment.id if equipment else None,
            style_name=(bs.style_name or None) and bs.style_name[:160],
            bjcp_category=(bs.style_category or None) and bs.style_category[:80],
            batch_size_liters=batch_l,
            target_og=_q(target_og, "0.0001") if target_og else None,
            target_carbonation_volumes=(
                _q(bs.carbonation_vols, "0.001") if bs.carbonation_vols else None
            ),
            boil_duration_minutes=(
                int(bs.equipment.boil_time_min)
                if bs.equipment and bs.equipment.boil_time_min is not None
                else None
            ),
            equipment_snapshot=(
                {k: _s(v) if isinstance(v, Decimal) else v for k, v in vars(bs.equipment).items()}
                if bs.equipment
                else None
            ),
            calculation_inputs=source,
            calculation_outputs=None,
            model_versions={"source": IMPORT_MODEL},
            notes=bs.notes,
        )
        self.db.add(version)
        self.db.flush()
        for line in lines:
            line.recipe_version_id = version.id
            self.db.add(line)
        sequence = 0
        for step in bs.mash_steps:
            self.db.add(
                RecipeProcessStep(
                    recipe_version_id=version.id,
                    step_type="MASH",
                    sequence=sequence,
                    name=(step.name or "Mash step")[:160],
                    duration_minutes=int(step.time_min) if step.time_min is not None else None,
                    temperature_c=_q(_f_to_c(step.temp_f), "0.001") if step.temp_f else None,
                    details={"temperature_f": _s(step.temp_f)},
                )
            )
            sequence += 1
        if version.boil_duration_minutes:
            self.db.add(
                RecipeProcessStep(
                    recipe_version_id=version.id,
                    step_type="BOIL",
                    sequence=sequence,
                    name="Boil",
                    duration_minutes=version.boil_duration_minutes,
                    details={},
                )
            )
        audit(
            self.db,
            self.user.id,
            "RECIPE_IMPORTED",
            "RecipeVersion",
            version.id,
            {"source": SOURCE, "source_id": source_id},
        )
        self.imported_ids.add(source_id)
        self.report.recipes_imported += 1


def import_beersmith_recipes(db: Session, user: User, recipes: list[BsRecipe]) -> ImportReport:
    """Import recipes in one transaction. Nothing is saved if any recipe fails."""
    report = ImportReport()
    importer = _Importer(db, user, report)
    for bs in recipes:
        importer.recipe(bs)
    audit(
        db,
        user.id,
        "BEERSMITH_IMPORT_COMPLETED",
        "User",
        user.id,
        {
            "recipes_imported": report.recipes_imported,
            "recipes_already_present": report.recipes_already_present,
            "recipes_skipped": len(report.recipes_skipped),
            "import_id": str(uuid.uuid4()),
        },
    )
    db.commit()
    return report
