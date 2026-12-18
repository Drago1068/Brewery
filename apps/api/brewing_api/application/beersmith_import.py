"""Save recipes read from a BeerSmith backup into the brewing record.

Each BeerSmith recipe becomes a recipe with one version. Ingredients and
equipment profiles are created once per name and reused. A recipe is matched by
BeerSmith's own record id: importing the same backup again adds nothing, and a
recipe that changed in BeerSmith since the last import gets a new version.

BeerSmith's own targets, equipment and brew-day readings are kept on the version
as its source record (``source_record``). Our own calculations run on import
with stated assumptions (``calculation_inputs``), so imported versions can be
scaled and compared. Targets BeerSmith did not record stay blank.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass, field, fields, replace
from decimal import ROUND_HALF_UP, Decimal

from importers.beersmith import EquipmentProfile as BsEquipment
from importers.beersmith import Recipe as BsRecipe
from importers.beersmith import Style as BsStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from brewing_api.application.brewing_core import _calculate, _equipment_snapshot
from brewing_api.application.errors import DomainError
from brewing_api.application.events import audit
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.recipes.models import (
    Recipe,
    RecipeIngredient,
    RecipeProcessDetail,
    RecipeProcessStep,
    RecipeVersion,
)
from brewing_api.domain.styles.models import RANGES, StyleGuideline

SOURCE = "beersmith3"
IMPORT_MODEL = "beersmith3-import-v2"

LITERS_PER_GALLON = Decimal("3.785411784")
GRAMS_PER_OUNCE = Decimal("28.349523125")
GRAMS_PER_POUND = Decimal("453.59237")
SUCROSE_PPG = Decimal("46.214")
BEERSMITH_DEFAULT_OG = Decimal("1.050")

# Assumptions for our own calculations where BeerSmith's file does not say.
DEFAULT_ATTENUATION = Decimal("0.75")
DEFAULT_MASH_RATIO = Decimal("2.6")  # L/kg, about 1.25 qt/lb
DEFAULT_GRAIN_C = Decimal("20")
DEFAULT_MASH_C = Decimal("66.67")
DEFAULT_CARBONATION = Decimal("2.4")
CALCULATION_MODELS = {
    "bitterness": "tinseth-beersmith-calibrated-v1",
    "color": "morey-v1",
    "abv": "simple-131.25-v1",
    "units": "canonical-si-v1",
}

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

# Teaspoons per spoon unit, and approximate grams per level teaspoon of common salts.
SPOON_TSP = {"tsp": Decimal("1"), "tbsp": Decimal("3")}
SALT_GRAMS_PER_TSP = {
    "gypsum": Decimal("4.0"),
    "calcium chloride": Decimal("3.4"),
    "epsom": Decimal("4.5"),
    "baking soda": Decimal("4.6"),
    "chalk": Decimal("1.8"),
    "pickling lime": Decimal("2.3"),
    "canning salt": Decimal("6.0"),
    "table salt": Decimal("6.0"),
    "salt": Decimal("6.0"),
}
LIQUIDS = ("acid", "lactic", "phosphoric", "extract", "liquid", "solution")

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
class _Imported:
    recipe_id: uuid.UUID
    latest_version: int
    fingerprints: set[str]


@dataclass
class ImportReport:
    recipes_imported: int = 0
    recipes_already_present: int = 0
    recipes_updated: int = 0
    recipes_skipped: list[str] = field(default_factory=list)
    equipment_created: int = 0
    ingredients_created: int = 0
    recipes_with_measurements: int = 0
    process_details_added: int = 0
    warnings: list[str] = field(default_factory=list)


def _q(value: Decimal, places: str) -> Decimal:
    return value.quantize(Decimal(places), rounding=ROUND_HALF_UP)


def _f_to_c(value: Decimal) -> Decimal:
    return (value - Decimal("32")) * Decimal("5") / Decimal("9")


def _gal_to_l(value: Decimal | None) -> Decimal:
    return Decimal("0") if value is None else value * LITERS_PER_GALLON


def _s(value: Decimal | None) -> str | None:
    return None if value is None else format(value.normalize(), "f")


PRIMERS = {
    "Corn Sugar": "corn_sugar",
    "Table Sugar": "table_sugar",
    "Dry Malt Extract": "dme",
    "Honey": "honey",
}
IONS = ("calcium", "magnesium", "sodium", "sulfate", "chloride", "bicarbonate")


def _c(value_f: Decimal | None) -> str | None:
    return None if value_f is None else _s(_q(_f_to_c(value_f), "0.1"))


def _ions(water) -> dict:
    return {ion: _s(getattr(water, f"{ion}_ppm")) for ion in IONS}


def process_details(bs: BsRecipe) -> dict:
    """BeerSmith's fermentation profile, carbonation, starter and water for one
    recipe, in the shape of RecipeProcessDetail (C, L)."""
    details: dict = {}
    if bs.fermentation and bs.fermentation.stages:
        details["fermentation"] = {
            "profile": bs.fermentation.name,
            "steps": [
                {
                    "name": stage.name,
                    "days": _s(stage.days or Decimal("0")),
                    "temperature_c": _c(stage.temp_f) or "20",
                    "end_temperature_c": _c(stage.end_temp_f),
                }
                for stage in bs.fermentation.stages
            ],
        }
    if bs.carbonation:
        method = bs.carbonation.method
        details["carbonation"] = {
            "method": method,
            "volumes": _s(bs.carbonation_vols or DEFAULT_CARBONATION),
            "temperature_c": _c(bs.carbonation.temp_f) or ("3.3" if method == "keg" else "20"),
            "primer": PRIMERS.get(bs.carbonation.primer or "") if method != "keg" else None,
        }
    if bs.starter:
        st = bs.starter
        details["yeast_starter"] = {
            "yeast_form": st.yeast_form,
            "packs": _s(st.packs if st.packs and st.packs > 0 else Decimal("1")),
            "cells_per_pack_billion": _s(st.cells_billion or Decimal("100")),
            "package_date": st.package_date,
            "pitch_rate": "0.75",
            "use_starter": st.use_starter,
            "starter_liters": _s(_q(st.size_liters, "0.01")) if st.size_liters else "0",
            "starter_gravity": _s(st.gravity) if st.gravity and st.gravity > 1 else "1.036",
            "stir_plate": st.stir_plate,
        }
    source = next((w for w in bs.waters if w.name), None)
    if bs.target_water or source:
        details["water"] = {
            "profile_name": bs.target_water.name if bs.target_water else None,
            "target": _ions(bs.target_water) if bs.target_water else {},
            "source_name": source.name if source else None,
            "source": _ions(source) if source else None,
        }
    return details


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


# Parsed after the first imports; left out of the fingerprint so recipes already
# imported still match (re-import fills these in instead of adding versions).
_NOT_FINGERPRINTED = {"fermentation", "carbonation", "starter", "target_water"}


def content_fingerprint(bs: BsRecipe) -> str:
    """Hash of everything BeerSmith holds for the recipe except where it is filed
    (same text as the dataclass repr of the original fields)."""
    plain = replace(bs, folder=None)
    text = (
        "Recipe("
        + ", ".join(
            f"{f.name}={getattr(plain, f.name)!r}"
            for f in fields(plain)
            if f.name not in _NOT_FINGERPRINTED
        )
        + ")"
    )
    return hashlib.sha256(text.encode()).hexdigest()[:24]


def _malt_spec(attributes: dict) -> tuple:
    return attributes.get("color_lovibond"), attributes.get("yield_percent")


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
        self.by_id = {i.id: i for i in self.ingredients.values()}
        self.imported: dict[str, _Imported] = {}
        self.details_filled: set[uuid.UUID] = set()
        rows = db.execute(
            select(RecipeVersion.recipe_id, RecipeVersion.source_record)
            .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
            .where(Recipe.owner_id == user.id)
        )
        for recipe_id, record in rows:
            if isinstance(record, dict) and record.get("source") == SOURCE:
                entry = self.imported.setdefault(
                    record.get("source_id"), _Imported(recipe_id, 0, set())
                )
                entry.fingerprints.add(record.get("fingerprint"))
        for entry in self.imported.values():
            entry.latest_version = db.scalar(
                select(func.max(RecipeVersion.version_number)).where(
                    RecipeVersion.recipe_id == entry.recipe_id
                )
            )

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
            whirlpool_minutes=int(bs.whirlpool_time_min or 0),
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
        if (
            existing is not None
            and category in {"FERMENTABLE", "ADJUNCT"}
            and _malt_spec(existing.attributes) != _malt_spec(attributes)
        ):
            # Same name, different malt (e.g. chocolate malt at 350 and 533 L).
            color, yield_percent = (
                _s(_q(Decimal(v or "0"), "0.1")) for v in _malt_spec(attributes)
            )
            name = f"{name[:150]} ({color} L, {yield_percent}%)"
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
        self.by_id[ingredient.id] = ingredient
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
            whirlpool_c = None
            note = None
            if stage == "WHIRLPOOL" and h.whirlpool_temp_f is not None:
                whirlpool_c = _q(_f_to_c(h.whirlpool_temp_f), "0.01")
                note = f"whirlpool {_s(h.whirlpool_temp_f)} F"
            lines.append(
                RecipeIngredient(
                    ingredient_id=ing.id,
                    amount=_q(h.amount_oz * GRAMS_PER_OUNCE, "0.0001"),
                    unit="g",
                    use_stage=stage,
                    timing_minutes=None if timing is None else min(int(timing), 10080),
                    hop_alpha_acid_percent=_q(alpha, "0.001"),
                    whirlpool_temperature_c=whirlpool_c,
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
            if m.units in SPOON_TSP:
                # Salts measured by the spoon are solids: weigh them, don't call them liquid.
                grams_per_tsp = next(
                    (g for key, g in SALT_GRAMS_PER_TSP.items() if key in lower), None
                )
                if grams_per_tsp is not None:
                    unit, factor = "g", grams_per_tsp * SPOON_TSP[m.units]
                elif not any(k in lower for k in LIQUIDS):
                    self.report.warnings.append(
                        f"{bs.name}: {m.name} measured in {m.units}; saved by volume"
                    )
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

    def calculate(
        self,
        bs: BsRecipe,
        lines: list[RecipeIngredient],
        equipment: EquipmentProfile | None,
        batch_l: Decimal | None,
        boil_minutes: int | None,
        mash_temp_f: Decimal | None,
    ) -> tuple[dict | None, dict | None, Decimal | None]:
        """Run our own calculations so the version can be scaled and compared later.
        BeerSmith's numbers stay in the source record."""
        if equipment is None or not batch_l:
            return None, None, None
        attenuation = DEFAULT_ATTENUATION
        yeast = bs.yeasts[0] if bs.yeasts else None
        if yeast and yeast.min_attenuation_pct and yeast.max_attenuation_pct:
            attenuation = (yeast.min_attenuation_pct + yeast.max_attenuation_pct) / Decimal("200")
            if not Decimal("0.4") <= attenuation <= Decimal("0.95"):
                attenuation = DEFAULT_ATTENUATION
        attenuation = _q(attenuation, "0.00001")
        mash_c = _q(_f_to_c(mash_temp_f), "0.01") if mash_temp_f else DEFAULT_MASH_C
        carbonation = bs.carbonation_vols if bs.carbonation_vols else DEFAULT_CARBONATION
        resolved = [(line, self.by_id[line.ingredient_id], None) for line in lines]
        try:
            inputs, outputs = _calculate(
                resolved,
                equipment,
                batch_l,
                boil_minutes if boil_minutes is not None else 60,
                attenuation,
                DEFAULT_MASH_RATIO,
                DEFAULT_GRAIN_C,
                mash_c,
                carbonation,
            )
        except (DomainError, ValueError, ArithmeticError) as error:
            self.report.warnings.append(f"{bs.name}: no calculations ({error})")
            return None, None, None
        return inputs, outputs, attenuation

    def add_details(self, bs: BsRecipe, version_id: uuid.UUID) -> bool:
        self.details_filled.add(version_id)
        details = process_details(bs)
        if not details:
            return False
        self.db.add(RecipeProcessDetail(recipe_version_id=version_id, **details))
        return True

    def backfill_details(self, bs: BsRecipe, recipe_id: uuid.UUID, fingerprint: str) -> None:
        """Recipes imported before process details existed get them on re-import."""
        versions = self.db.scalars(
            select(RecipeVersion).where(RecipeVersion.recipe_id == recipe_id)
        )
        for version in versions:
            if (version.source_record or {}).get("fingerprint") != fingerprint:
                continue
            if version.id in self.details_filled:
                continue
            exists = self.db.scalar(
                select(RecipeProcessDetail.id).where(
                    RecipeProcessDetail.recipe_version_id == version.id
                )
            )
            if exists is None and self.add_details(bs, version.id):
                self.report.process_details_added += 1

    def recipe(self, bs: BsRecipe) -> None:
        source_id = source_key(bs)
        fingerprint = content_fingerprint(bs)
        previous = self.imported.get(source_id)
        if previous is not None and fingerprint in previous.fingerprints:
            self.report.recipes_already_present += 1
            self.backfill_details(bs, previous.recipe_id, fingerprint)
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
        mash_temp_f = first_step.temp_f if first_step and first_step.temp_f else None
        mash_minutes = sum(int(s.time_min or 0) for s in bs.mash_steps) or 60
        # BeerSmith stores 1.050 as the desired OG until the brewer sets one, so that
        # value is not trusted as a target; it stays in the source record.
        target_og = (
            bs.target_og
            if bs.target_og and bs.target_og > 1 and bs.target_og != BEERSMITH_DEFAULT_OG
            else None
        )
        mash_ph = bs.target_mash_ph if bs.target_mash_ph and bs.target_mash_ph > 0 else None
        measured = {k: _s(v) for k, v in vars(bs.measured).items() if v is not None}
        if measured:
            self.report.recipes_with_measurements += 1
        source = {
            "source": SOURCE,
            "source_id": source_id,
            "fingerprint": fingerprint,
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
                "ibu": _s(sum((h.ibu_contribution or Decimal("0") for h in bs.hops), Decimal("0"))),
            },
            "equipment": (
                {k: _s(v) if isinstance(v, Decimal) else v for k, v in vars(bs.equipment).items()}
                if bs.equipment
                else None
            ),
            "waters": [{"name": w.name, "gallons": _s(w.amount_gal)} for w in bs.waters if w.name],
            "measured": measured,
        }
        batch_l = (
            _q(_gal_to_l(bs.equipment.batch_volume_gal), "0.001")
            if bs.equipment and bs.equipment.batch_volume_gal
            else None
        )
        boil_minutes = (
            int(bs.equipment.boil_time_min)
            if bs.equipment and bs.equipment.boil_time_min is not None
            else None
        )
        inputs, outputs, attenuation = self.calculate(
            bs, lines, equipment, batch_l, boil_minutes, mash_temp_f
        )
        if previous is None:
            recipe = Recipe(owner_id=self.user.id, name=bs.name.strip()[:160])
            self.db.add(recipe)
            self.db.flush()
            version_number = 1
        else:
            recipe = self.db.get(Recipe, previous.recipe_id)
            version_number = previous.latest_version + 1
        model_versions = {"source": IMPORT_MODEL}
        if outputs is not None:
            model_versions.update(CALCULATION_MODELS)
        version = RecipeVersion(
            recipe_id=recipe.id,
            version_number=version_number,
            target_mash_temperature=_q(mash_temp_f, "0.01") if mash_temp_f else None,
            mash_temperature_unit="degF",
            target_mash_ph=_q(mash_ph, "0.01") if mash_ph else None,
            mash_ph_tolerance=Decimal("0.10"),
            # BeerSmith has no mash gravity target; set one before brewing.
            target_mash_gravity=None,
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
            boil_duration_minutes=boil_minutes,
            apparent_attenuation=attenuation,
            equipment_snapshot=_equipment_snapshot(equipment) if equipment else None,
            calculation_inputs=inputs,
            calculation_outputs=outputs,
            source_record=source,
            model_versions=model_versions,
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
        self.add_details(bs, version.id)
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
            "RECIPE_IMPORTED" if previous is None else "RECIPE_REIMPORTED_CHANGED",
            "RecipeVersion",
            version.id,
            {"source": SOURCE, "source_id": source_id, "version_number": version_number},
        )
        if previous is None:
            self.imported[source_id] = _Imported(recipe.id, version_number, {fingerprint})
            self.report.recipes_imported += 1
        else:
            previous.latest_version = version_number
            previous.fingerprints.add(fingerprint)
            self.report.recipes_updated += 1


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


def import_beersmith_styles(db: Session, user: User, styles: list[BsStyle]) -> int:
    """Save style ranges the brewer has in BeerSmith; styles already saved are kept."""
    existing = {
        (s.guide, s.name)
        for s in db.scalars(select(StyleGuideline).where(StyleGuideline.owner_id == user.id))
    }
    created = 0
    for style in styles:
        guide = (style.guide or "Unspecified")[:60]
        key = (guide, style.name[:160])
        if key in existing:
            continue
        values = {}
        for name in RANGES:
            low, high = getattr(style, name)
            values[f"{name}_min"] = low
            values[f"{name}_max"] = high
        db.add(
            StyleGuideline(
                owner_id=user.id,
                name=key[1],
                guide=guide,
                category=(style.category or None) and style.category[:120],
                code=style.code,
                **values,
            )
        )
        existing.add(key)
        created += 1
    db.commit()
    return created
