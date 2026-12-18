"""Import BeerSmith's ingredient library (Grain/Hops/Yeast/Misc.bsmx): each
ingredient's description, specs, origin, brand and price, and what BeerSmith
had in inventory (as one opening lot per ingredient).

Names follow the recipe importer's rules, so a catalog entry and the same
ingredient in an imported recipe are one ingredient. Running it again only
fills in what is missing: descriptions and specs already set are kept, and the
opening lot is added once.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

from importers.beersmith import GRAIN_TYPE, HOP_FORM, MISC_UNITS, read_bsmx
from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.beersmith_import import (
    GRAMS_PER_OUNCE,
    MISC_TO_CANONICAL,
    SALT_GRAMS_PER_TSP,
    SPOON_TSP,
    SUCROSE_PPG,
    WATER_SALTS,
    ImportReport,
    _f_to_c,
    _Importer,
    _q,
    _s,
)
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient, IngredientLot, Supplier
from brewing_api.domain.inventory.models import InventoryTransaction

OPENING_LOT = "BeerSmith inventory"
HOP_TYPE = {"0": "bittering", "1": "aroma", "2": "both"}
YEAST_TYPE = {"0": "ale", "1": "lager", "2": "wine", "3": "champagne", "4": "wheat"}
YEAST_FORM = {"0": "liquid", "1": "dry", "2": "slant", "3": "culture"}
FLOCCULATION = {"0": "low", "1": "medium", "2": "high", "3": "very high"}


@dataclass
class CatalogReport:
    ingredients_created: int = 0
    ingredients_described: int = 0
    opening_lots: int = 0
    inventory_value: Decimal = Decimal("0")
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Entry:
    name: str
    category: str
    unit: str
    attributes: dict
    manufacturer: str | None
    notes: str | None
    supplier: str | None
    # Inventory in the canonical unit, and BeerSmith's price per canonical unit.
    inventory: Decimal | None
    unit_price: Decimal | None


def _t(el: ET.Element, tag: str) -> str | None:
    value = el.findtext(tag)
    value = value.strip() if value else None
    return value or None


def _d(el: ET.Element, tag: str) -> Decimal | None:
    try:
        value = _t(el, tag)
        return None if value is None else Decimal(value)
    except ArithmeticError:
        return None


def _clean(attributes: dict) -> dict:
    return {k: v for k, v in attributes.items() if v not in (None, "", "0")}


def _per(price: Decimal | None, factor: Decimal) -> Decimal | None:
    return None if not price or price <= 0 else price / factor


def _grain(el: ET.Element) -> tuple[_Entry, dict]:
    yield_pct = _d(el, "F_G_YIELD")
    ppg = (yield_pct or Decimal("0")) * SUCROSE_PPG / Decimal("100")
    attributes = {"color_lovibond": _s(_d(el, "F_G_COLOR")), "yield_percent": _s(yield_pct)}
    category = "FERMENTABLE" if Decimal("1") <= ppg <= Decimal("60") else "ADJUNCT"
    if category == "FERMENTABLE":
        attributes["potential_ppg"] = _s(_q(ppg, "0.01"))
    extra = {
        "type": GRAIN_TYPE.get(_t(el, "F_G_TYPE") or ""),
        "origin": _t(el, "F_G_ORIGIN"),
        "protein_percent": _s(_d(el, "F_G_PROTEIN")),
        "moisture_percent": _s(_d(el, "F_G_MOISTURE")),
        "diastatic_power_lintner": _s(_d(el, "F_G_DIASTATIC_POWER")),
        "max_in_batch_percent": _s(_d(el, "F_G_MAX_IN_BATCH")),
    }
    inventory = _d(el, "F_G_INVENTORY")  # ounces
    entry = _Entry(
        name=_t(el, "F_G_NAME") or "",
        category=category,
        unit="g",
        attributes=attributes,
        manufacturer=_t(el, "F_G_SUPPLIER"),
        notes=_t(el, "F_G_NOTES"),
        supplier=_t(el, "F_G_SUPPLIER"),
        inventory=None if inventory is None else inventory * GRAMS_PER_OUNCE,
        unit_price=_per(_d(el, "F_G_PRICE"), GRAMS_PER_OUNCE),
    )
    return entry, _clean(extra)


def _hop(el: ET.Element) -> tuple[_Entry, dict]:
    alpha = _d(el, "F_H_ALPHA") or Decimal("0")
    form = HOP_FORM.get(_t(el, "F_H_FORM") or "", "pellet")
    extra = {
        "type": HOP_TYPE.get(_t(el, "F_H_TYPE") or ""),
        "origin": _t(el, "F_H_ORIGIN"),
        "beta_acid_percent": _s(_d(el, "F_H_BETA")),
        "hsi_percent": _s(_d(el, "F_H_HSI")),
    }
    inventory = _d(el, "F_H_INVENTORY")  # ounces
    entry = _Entry(
        name=_t(el, "F_H_NAME") or "",
        category="HOP",
        unit="g",
        attributes={"alpha_acid_percent": _s(alpha), "form": form},
        manufacturer=None,
        notes=_t(el, "F_H_NOTES"),
        supplier=None,
        inventory=None if inventory is None else inventory * GRAMS_PER_OUNCE,
        unit_price=_per(_d(el, "F_H_PRICE"), GRAMS_PER_OUNCE),
    )
    return entry, _clean(extra)


def _yeast(el: ET.Element) -> tuple[_Entry, dict]:
    lab, product = _t(el, "F_Y_LAB"), _t(el, "F_Y_PRODUCT_ID")
    label = " ".join(p for p in (lab, product, (_t(el, "F_Y_NAME") or "")) if p) or "Yeast"
    min_c, max_c = _d(el, "F_Y_MIN_TEMP"), _d(el, "F_Y_MAX_TEMP")
    extra = {
        "type": YEAST_TYPE.get(_t(el, "F_Y_TYPE") or ""),
        "yeast_form": YEAST_FORM.get(_t(el, "F_Y_FORM") or ""),
        "product_id": product,
        "flocculation": FLOCCULATION.get(_t(el, "F_Y_FLOCCULATION") or ""),
        "min_temperature_c": _s(_q(_f_to_c(min_c), "0.1")) if min_c else None,
        "max_temperature_c": _s(_q(_f_to_c(max_c), "0.1")) if max_c else None,
        "alcohol_tolerance_percent": _s(_d(el, "F_Y_TOLERANCE")),
        "best_for": _t(el, "F_Y_BEST_FOR"),
    }
    entry = _Entry(
        name=label,
        category="YEAST",
        unit="each",
        attributes={
            "min_attenuation_percent": _s(_d(el, "F_Y_MIN_ATTENUATION")),
            "max_attenuation_percent": _s(_d(el, "F_Y_MAX_ATTENUATION")),
        },
        manufacturer=lab,
        notes=_t(el, "F_Y_NOTES"),
        supplier=None,
        inventory=_d(el, "F_Y_INVENTORY"),
        unit_price=_per(_d(el, "F_Y_PRICE"), Decimal("1")),
    )
    return entry, _clean(extra)


def _misc(el: ET.Element) -> tuple[_Entry, dict] | None:
    name = _t(el, "F_M_NAME") or ""
    units = MISC_UNITS.get(_t(el, "F_M_UNITS") or "")
    conversion = MISC_TO_CANONICAL.get(units or "")
    if conversion is None:
        return None
    unit, factor = conversion
    lower = name.lower()
    if units in SPOON_TSP:
        grams = next((g for key, g in SALT_GRAMS_PER_TSP.items() if key in lower), None)
        if grams is not None:
            unit, factor = "g", grams * SPOON_TSP[units]
    category = "WATER_ADDITION" if any(k in lower for k in WATER_SALTS) else "MISCELLANEOUS"
    inventory = _d(el, "F_M_INVENTORY")
    entry = _Entry(
        name=name,
        category=category,
        unit=unit,
        attributes={},
        manufacturer=None,
        notes=_t(el, "F_M_NOTES"),
        supplier=None,
        inventory=None if inventory is None else inventory * factor,
        unit_price=_per(_d(el, "F_M_PRICE"), factor),
    )
    return entry, _clean({"use_for": _t(el, "F_M_USE_FOR"), "beersmith_unit": units})


def _entries(folder: Path, report: CatalogReport):
    for filename, tag, parse in (
        ("Grain.bsmx", "Grain", _grain),
        ("Hops.bsmx", "Hops", _hop),
        ("Yeast.bsmx", "Yeast", _yeast),
        ("Misc.bsmx", "Misc", _misc),
    ):
        path = folder / filename
        if not path.is_file():
            report.warnings.append(f"No {filename} in the folder; skipped")
            continue
        for el in read_bsmx(path).iter(tag):
            if el.find("F_G_NAME" if tag == "Grain" else f"F_{tag[0]}_NAME") is None:
                continue
            parsed = parse(el)
            if parsed is None:
                continue
            entry, extra = parsed
            if entry.name:
                yield entry, extra


def import_beersmith_catalog(
    db: Session, user: User, folder: str | Path, *, with_inventory: bool = True
) -> CatalogReport:
    report = CatalogReport()
    importer = _Importer(db, user, ImportReport())
    suppliers = {
        s.name: s for s in db.scalars(select(Supplier).where(Supplier.owner_id == user.id))
    }
    opening = list(
        db.scalars(
            select(IngredientLot.ingredient_id).where(
                IngredientLot.owner_id == user.id, IngredientLot.lot_code.like(f"{OPENING_LOT}%")
            )
        )
    )
    lotted, numbered = set(opening), len(opening)
    for entry, extra in _entries(Path(folder), report):
        before = importer.report.ingredients_created
        ingredient: Ingredient = importer.ingredient(
            entry.name, entry.category, entry.unit, entry.attributes, entry.manufacturer
        )
        if importer.report.ingredients_created > before:
            report.ingredients_created += 1
            ingredient.notes = None
        # Fill in what is missing; never overwrite what the brewer set.
        attributes = dict(ingredient.attributes or {})
        added = {k: v for k, v in extra.items() if k not in attributes}
        if added:
            ingredient.attributes = {**attributes, **added}
        if entry.notes and (not ingredient.notes or ingredient.notes == "Imported from BeerSmith"):
            ingredient.notes = entry.notes[:4000]
            report.ingredients_described += 1
        if entry.manufacturer and not ingredient.manufacturer:
            ingredient.manufacturer = entry.manufacturer[:180]
        if entry.unit_price and "price_per_unit" not in (ingredient.attributes or {}):
            ingredient.attributes = {
                **(ingredient.attributes or {}),
                "price_per_unit": _s(_q(entry.unit_price, "0.000001")),
            }
        if (
            with_inventory
            and entry.inventory
            and entry.inventory > 0
            and ingredient.canonical_unit == entry.unit
            and ingredient.id not in lotted
        ):
            # BeerSmith may list one ingredient several times (one per brand or
            # shop): each entry with stock becomes its own lot.
            supplier = None
            if entry.supplier:
                supplier = suppliers.get(entry.supplier[:180])
                if supplier is None:
                    supplier = Supplier(owner_id=user.id, name=entry.supplier[:180])
                    db.add(supplier)
                    db.flush()
                    suppliers[supplier.name] = supplier
            quantity = _q(entry.inventory, "0.0001")
            cost = _q(quantity * entry.unit_price, "0.01") if entry.unit_price else None
            lot = IngredientLot(
                owner_id=user.id,
                ingredient_id=ingredient.id,
                supplier_id=supplier.id if supplier else None,
                lot_code=f"{OPENING_LOT} {numbered + report.opening_lots + 1}",
                received_quantity=quantity,
                unit=ingredient.canonical_unit,
                cost=cost,
                notes="Amount BeerSmith had in inventory when imported",
            )
            db.add(lot)
            db.flush()
            db.add(
                InventoryTransaction(
                    owner_id=user.id,
                    ingredient_id=ingredient.id,
                    ingredient_lot_id=lot.id,
                    transaction_type="PURCHASE",
                    quantity=quantity,
                    unit=ingredient.canonical_unit,
                    reference_type="IngredientLot",
                    reference_id=lot.id,
                    note="BeerSmith inventory import",
                )
            )
            report.opening_lots += 1
            report.inventory_value += cost or 0
    db.commit()
    return report
