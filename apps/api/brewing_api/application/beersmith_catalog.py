"""Import BeerSmith's ingredient library (Grain/Hops/Yeast/Misc.bsmx): each
ingredient's description, specs, origin, brand and price, and what BeerSmith
had in inventory (as one opening lot per ingredient).

Names follow the recipe importer's rules, so a catalog entry and the same
ingredient in an imported recipe are one ingredient. Running it again only
fills in what is missing: descriptions and specs already set are kept, and the
opening lot is added once.

Inventory amounts stay in step with BeerSmith: each import remembers the amount
BeerSmith had (attributes["beersmith_inventory"]). When a later file has a
different amount, on-hand stock is counted to it (an ADJUSTMENT). When BeerSmith's
amount is unchanged, stock changed in the app (brew days, counts) is left alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from xml.etree import ElementTree as ET

from importers.beersmith import GRAIN_TYPE, HOP_FORM, MISC_UNITS, parse_bsmx, read_bsmx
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
from brewing_api.application.stock import _available, adjust_on_hand
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient, IngredientLot, Supplier
from brewing_api.domain.inventory.models import InventoryTransaction

OPENING_LOT = "BeerSmith inventory"
LAST_AMOUNT = "beersmith_inventory"
FILE_OF = {
    "FERMENTABLE": "Grain.bsmx",
    "ADJUNCT": "Grain.bsmx",
    "HOP": "Hops.bsmx",
    "YEAST": "Yeast.bsmx",
    "MISCELLANEOUS": "Misc.bsmx",
    "WATER_ADDITION": "Misc.bsmx",
}
HOP_TYPE = {"0": "bittering", "1": "aroma", "2": "both"}
YEAST_TYPE = {"0": "ale", "1": "lager", "2": "wine", "3": "champagne", "4": "wheat"}
YEAST_FORM = {"0": "liquid", "1": "dry", "2": "slant", "3": "culture"}
FLOCCULATION = {"0": "low", "1": "medium", "2": "high", "3": "very high"}


@dataclass
class CatalogReport:
    ingredients_created: int = 0
    ingredients_described: int = 0
    opening_lots: int = 0
    inventory_updated: int = 0
    inventory_cleared: int = 0
    files_read: set[str] = field(default_factory=set)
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


FILES = (
    ("Grain.bsmx", "Grain", _grain),
    ("Hops.bsmx", "Hops", _hop),
    ("Yeast.bsmx", "Yeast", _yeast),
    ("Misc.bsmx", "Misc", _misc),
)
# A tag only that kind of library file has, to recognise a file whatever it is called.
MARKERS = {
    "Grain.bsmx": "<F_G_NAME>",
    "Hops.bsmx": "<F_H_NAME>",
    "Yeast.bsmx": "<F_Y_NAME>",
    "Misc.bsmx": "<F_M_NAME>",
}


def _entries(folder: Path | None, report: CatalogReport, texts: dict[str, str] | None = None):
    for filename, tag, parse in FILES:
        if texts is not None:
            if filename not in texts:
                report.warnings.append(f"No {filename}; skipped")
                continue
            root = parse_bsmx(texts[filename])
            report.files_read.add(filename)
        else:
            path = folder / filename
            if not path.is_file():
                report.warnings.append(f"No {filename} in the folder; skipped")
                continue
            root = read_bsmx(path)
        report.files_read.add(filename)
        # The library is <Tag><Data>...</Data></Tag>. BeerSmith also leaves loose copies
        # after it (no _PERMID_, older stock snapshots); counting those would add the
        # same bag up several times, so only the library itself is read.
        library = [el for top in root.findall(tag) for data in top.findall("Data") for el in data]
        for el in library:
            if el.tag != tag:
                continue
            if el.find("F_G_NAME" if tag == "Grain" else f"F_{tag[0]}_NAME") is None:
                continue
            parsed = parse(el)
            if parsed is None:
                continue
            entry, extra = parsed
            if entry.name:
                yield entry, extra


def import_beersmith_catalog(
    db: Session,
    user: User,
    folder: str | Path | None,
    *,
    with_inventory: bool = True,
    texts: dict[str, str] | None = None,
) -> CatalogReport:
    """From a folder holding Grain/Hops/Yeast/Misc.bsmx, or from their texts keyed by
    those names (an upload)."""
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
    # BeerSmith may list one ingredient several times; amounts add up per ingredient.
    totals: dict = {}
    by_id: dict = {}
    for entry, extra in _entries(Path(folder) if folder else None, report, texts):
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
            and entry.inventory is not None
            and ingredient.canonical_unit == entry.unit
        ):
            totals[ingredient.id] = totals.get(ingredient.id, Decimal("0")) + entry.inventory
            by_id[ingredient.id] = ingredient
        if (
            with_inventory
            and entry.inventory
            and entry.inventory > 0
            and ingredient.canonical_unit == entry.unit
            and ingredient.id not in lotted
            and LAST_AMOUNT not in (ingredient.attributes or {})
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
    if with_inventory:
        _sync_amounts(db, user, totals, by_id, lotted, report)
        _clear_missing(db, user, totals, report)
    db.commit()
    return report


def _sync_amounts(db: Session, user: User, totals, by_id, lotted, report: CatalogReport) -> None:
    """Count stock to BeerSmith's amount where BeerSmith's amount changed since the
    last import. Ingredients first stocked by this import just remember the amount."""
    on_hand = _available(db, user, list(totals))
    for ingredient_id, raw in totals.items():
        ingredient = by_id[ingredient_id]
        amount = _q(raw, "0.0001")
        attributes = dict(ingredient.attributes or {})
        last = attributes.get(LAST_AMOUNT)
        new_lot = ingredient_id not in lotted and last is None
        if last is not None and Decimal(last) == amount:
            continue
        # A lot from an import made before amounts were remembered counts as "changed".
        if not new_lot and on_hand[ingredient_id] != amount:
            difference = amount - on_hand[ingredient_id]
            adjust_on_hand(
                db,
                user,
                ingredient,
                difference,
                "ADJUSTMENT",
                "Counted to BeerSmith's inventory",
                reference_type="BeerSmithImport",
            )
            report.inventory_updated += 1
        attributes[LAST_AMOUNT] = _s(amount)
        ingredient.attributes = attributes


def _clear_missing(db: Session, user: User, totals, report: CatalogReport) -> None:
    """Stock that came from an earlier BeerSmith import, for an ingredient BeerSmith no
    longer lists in that library file, is counted to zero. Ingredients bought in the
    app since (a lot not from BeerSmith) are left alone."""
    lots = list(db.scalars(select(IngredientLot).where(IngredientLot.owner_id == user.id)))
    from_beersmith = {lot.ingredient_id for lot in lots if lot.lot_code.startswith(OPENING_LOT)}
    bought_here = {lot.ingredient_id for lot in lots if not lot.lot_code.startswith(OPENING_LOT)}
    candidates = [i for i in from_beersmith - bought_here - set(totals)]
    if not candidates:
        return
    on_hand = _available(db, user, candidates)
    for ingredient in db.scalars(select(Ingredient).where(Ingredient.id.in_(candidates))):
        if FILE_OF.get(ingredient.category) not in report.files_read:
            continue
        if on_hand[ingredient.id] > 0:
            adjust_on_hand(
                db,
                user,
                ingredient,
                -on_hand[ingredient.id],
                "ADJUSTMENT",
                "Not in BeerSmith's inventory any more",
                reference_type="BeerSmithImport",
            )
            report.inventory_cleared += 1
        ingredient.attributes = {**(ingredient.attributes or {}), LAST_AMOUNT: "0"}
