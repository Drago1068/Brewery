"""Ingredient stock for a home brewer, on top of the inventory ledger.

Every change is a ledger transaction, so history is kept: a count is an
ADJUSTMENT by the difference, a purchase is a PURCHASE, brewing a batch is one
CONSUMPTION per ingredient (referencing the batch), and undoing that is a RETURN.
Quantities are in each ingredient's canonical unit (g, L or each); the phone
converts to the brewer's units.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import date
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from brewing_api.application.errors import ConflictError, DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.application.lab import _owned_batch
from brewing_api.application.recipe_rating import recipe_ratings
from brewing_api.application.recipes import get_owned_version, list_owned_recipes
from brewing_api.application.split_brew import in_fermenter
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient, IngredientLot, Supplier
from brewing_api.domain.inventory.models import (
    InventoryLocation,
    InventoryReservation,
    InventoryTransaction,
)
from brewing_api.domain.lab.models import LabBatch
from brewing_api.domain.recipes.models import RecipeIngredient
from brewing_api.platform.time import utc_now

ZERO = Decimal("0")
BATCH_REFERENCE = "LabBatch"
REORDER_AT = "reorder_at"


def _available(db: Session, user: User, ingredient_ids=None) -> dict[uuid.UUID, Decimal]:
    """On hand minus active reservations, per ingredient, in one query each."""
    sign = case(
        (InventoryTransaction.transaction_type.in_(("PURCHASE", "RETURN", "ADJUSTMENT")), 1),
        (InventoryTransaction.transaction_type.in_(("CONSUMPTION", "WASTE")), -1),
        else_=0,
    )
    query = (
        select(
            InventoryTransaction.ingredient_id,
            func.sum(InventoryTransaction.quantity * sign),
        )
        .where(InventoryTransaction.owner_id == user.id)
        .group_by(InventoryTransaction.ingredient_id)
    )
    reserved_query = (
        select(InventoryReservation.ingredient_id, func.sum(InventoryReservation.quantity))
        .where(InventoryReservation.owner_id == user.id, InventoryReservation.status == "ACTIVE")
        .group_by(InventoryReservation.ingredient_id)
    )
    if ingredient_ids is not None:
        query = query.where(InventoryTransaction.ingredient_id.in_(ingredient_ids))
        reserved_query = reserved_query.where(
            InventoryReservation.ingredient_id.in_(ingredient_ids)
        )
    result: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    for ingredient_id, total in db.execute(query):
        result[ingredient_id] += Decimal(total or 0)
    for ingredient_id, total in db.execute(reserved_query):
        result[ingredient_id] -= Decimal(total or 0)
    return result


def _signed():
    return case(
        (InventoryTransaction.transaction_type.in_(("PURCHASE", "RETURN", "ADJUSTMENT")), 1),
        (InventoryTransaction.transaction_type.in_(("CONSUMPTION", "WASTE")), -1),
        else_=0,
    )


def _lot_remaining(db: Session, user: User, ingredient_ids) -> dict[uuid.UUID, Decimal]:
    """What is left of each lot (purchases, use and counts booked against it)."""
    rows = db.execute(
        select(
            InventoryTransaction.ingredient_lot_id,
            func.sum(InventoryTransaction.quantity * _signed()),
        )
        .where(
            InventoryTransaction.owner_id == user.id,
            InventoryTransaction.ingredient_id.in_(ingredient_ids),
            InventoryTransaction.ingredient_lot_id.is_not(None),
        )
        .group_by(InventoryTransaction.ingredient_lot_id)
    )
    return {lot_id: Decimal(total or 0) for lot_id, total in rows}


def _open_lots(
    db: Session, user: User, ingredient: Ingredient
) -> list[tuple[IngredientLot | None, Decimal]]:
    """Lots with stock left, oldest first (soonest best-by, then purchase date),
    then whatever is on hand outside any lot as (None, amount)."""
    lots = list(
        db.scalars(
            select(IngredientLot).where(
                IngredientLot.owner_id == user.id, IngredientLot.ingredient_id == ingredient.id
            )
        )
    )
    remaining = _lot_remaining(db, user, [ingredient.id])
    lots.sort(
        key=lambda lot: (
            lot.best_by_date or lot.yeast_expiration_date or date.max,
            lot.purchase_date or date.max,
            lot.created_at,
        )
    )
    result: list[tuple[IngredientLot | None, Decimal]] = [
        (lot, remaining.get(lot.id, ZERO)) for lot in lots if remaining.get(lot.id, ZERO) > 0
    ]
    total = _available(db, user, [ingredient.id])[ingredient.id]
    loose = total - sum((amount for _, amount in result), ZERO)
    if loose > 0:
        result.append((None, loose))
    return result


def _take(lots, amount: Decimal) -> list[tuple[IngredientLot | None, Decimal]]:
    """Split an amount across open lots, oldest first."""
    parts = []
    for lot, left in lots:
        if amount <= 0:
            break
        part = min(left, amount)
        parts.append((lot, part))
        amount -= part
    return parts


# Specs shown and editable per ingredient type (BeerSmith's ingredient fields).
SPEC_KEYS = {
    "FERMENTABLE": (
        "type",
        "origin",
        "color_lovibond",
        "potential_ppg",
        "yield_percent",
        "protein_percent",
        "moisture_percent",
        "diastatic_power_lintner",
        "max_in_batch_percent",
    ),
    "ADJUNCT": ("type", "origin", "color_lovibond", "yield_percent", "max_in_batch_percent"),
    "HOP": ("type", "origin", "form", "alpha_acid_percent", "beta_acid_percent", "hsi_percent"),
    "YEAST": (
        "type",
        "yeast_form",
        "product_id",
        "min_attenuation_percent",
        "max_attenuation_percent",
        "flocculation",
        "min_temperature_c",
        "max_temperature_c",
        "alcohol_tolerance_percent",
        "best_for",
    ),
    "WATER_ADDITION": ("type", "strength_percent", "use_for"),
    "MISCELLANEOUS": ("type", "use_for"),
}
# Specs the recipe calculations read; they must stay numbers.
NUMERIC_SPECS = {
    "color_lovibond",
    "potential_ppg",
    "yield_percent",
    "protein_percent",
    "moisture_percent",
    "diastatic_power_lintner",
    "max_in_batch_percent",
    "alpha_acid_percent",
    "beta_acid_percent",
    "hsi_percent",
    "min_attenuation_percent",
    "max_attenuation_percent",
    "min_temperature_c",
    "max_temperature_c",
    "alcohol_tolerance_percent",
    "strength_percent",
}
# Pure sucrose gives 46 points per pound per gallon, so yield % converts to potential.
SUCROSE_PPG = Decimal("46")
# How each type is measured; other types let the brewer choose.
FIXED_UNITS = {"FERMENTABLE": "g", "ADJUNCT": "g", "HOP": "g", "YEAST": "each"}


def _unit_prices(db: Session, user: User) -> dict[uuid.UUID, Decimal]:
    """Price per canonical unit from each ingredient's most recent priced lot."""
    prices: dict[uuid.UUID, Decimal] = {}
    lots = db.scalars(
        select(IngredientLot)
        .where(IngredientLot.owner_id == user.id, IngredientLot.cost.is_not(None))
        .order_by(IngredientLot.purchase_date.asc().nulls_first(), IngredientLot.created_at)
    )
    for lot in lots:
        if lot.received_quantity > 0:
            prices[lot.ingredient_id] = lot.cost / lot.received_quantity
    return prices


def _price(ingredient: Ingredient, prices: dict) -> Decimal | None:
    if ingredient.id in prices:
        return prices[ingredient.id]
    value = (ingredient.attributes or {}).get("price_per_unit")
    return Decimal(str(value)) if value else None


def _names(db: Session, user: User, model) -> dict[uuid.UUID, str]:
    return {r.id: r.name for r in db.scalars(select(model).where(model.owner_id == user.id))}


def _sources(db: Session, user: User) -> dict[uuid.UUID, str]:
    """Where each ingredient is bought: the usual source, else the latest lot's supplier."""
    rows = db.execute(
        select(IngredientLot.ingredient_id, Supplier.name)
        .join(Supplier, Supplier.id == IngredientLot.supplier_id)
        .where(IngredientLot.owner_id == user.id)
        .order_by(IngredientLot.purchase_date.asc().nulls_first(), IngredientLot.created_at)
    )
    sources = {ingredient_id: name for ingredient_id, name in rows}
    usual = db.execute(
        select(Ingredient.id, Supplier.name)
        .join(Supplier, Supplier.id == Ingredient.supplier_id)
        .where(Ingredient.owner_id == user.id)
    )
    sources.update({ingredient_id: name for ingredient_id, name in usual})
    return sources


def _places(db: Session, user: User, available: dict) -> dict[uuid.UUID, list[str]]:
    """Storage places per ingredient. Lots without their own place, and stock outside
    any lot, are in the ingredient's usual place."""
    names = _names(db, user, InventoryLocation)
    if not names:
        return {}
    usual = {
        ingredient_id: location_id
        for ingredient_id, location_id in db.execute(
            select(Ingredient.id, Ingredient.location_id).where(Ingredient.owner_id == user.id)
        )
    }
    elsewhere = db.execute(
        select(
            IngredientLot.ingredient_id,
            IngredientLot.location_id,
            func.sum(InventoryTransaction.quantity * _signed()),
        )
        .join(InventoryTransaction, InventoryTransaction.ingredient_lot_id == IngredientLot.id)
        .where(IngredientLot.owner_id == user.id, IngredientLot.location_id.is_not(None))
        .group_by(IngredientLot.ingredient_id, IngredientLot.location_id)
    )
    away: dict[uuid.UUID, dict] = defaultdict(dict)
    for ingredient_id, location_id, amount in elsewhere:
        if amount and amount > 0:
            away[ingredient_id][location_id] = Decimal(amount)
    result: dict[uuid.UUID, list[str]] = {}
    for ingredient_id, location_id in usual.items():
        others = away.get(ingredient_id, {})
        places = set(others)
        if location_id and (not others or available[ingredient_id] > sum(others.values(), ZERO)):
            places.add(location_id)
        result[ingredient_id] = sorted(names[p] for p in places if p in names)
    return result


def _row(
    ingredient: Ingredient,
    on_hand: Decimal,
    price: Decimal | None,
    source: str | None = None,
    places: list[str] | None = None,
) -> dict:
    attributes = ingredient.attributes or {}
    return {
        "ingredient_id": ingredient.id,
        "name": ingredient.name,
        "category": ingredient.category,
        "unit": ingredient.canonical_unit,
        "on_hand": on_hand,
        "manufacturer": ingredient.manufacturer,
        "source": source,
        "locations": places or [],
        "specs": {
            k: attributes[k] for k in SPEC_KEYS.get(ingredient.category, ()) if attributes.get(k)
        },
        "price_per_unit": None if price is None else price.quantize(Decimal("0.000001")),
        "reorder_at": attributes.get(REORDER_AT),
        "low": is_low(attributes, on_hand),
    }


def is_low(attributes: dict, on_hand: Decimal) -> bool:
    """At or below the reorder level the brewer set (none set: never low)."""
    level = attributes.get(REORDER_AT)
    return level is not None and on_hand <= Decimal(str(level))


def list_stock(db: Session, user: User) -> list[dict]:
    """Every ingredient with brand, specs, price and what is on hand."""
    available = _available(db, user)
    prices = _unit_prices(db, user)
    ingredients = db.scalars(
        select(Ingredient)
        .where(Ingredient.owner_id == user.id)
        .order_by(Ingredient.category, Ingredient.name)
    )
    sources = _sources(db, user)
    places = _places(db, user, available)
    return [
        _row(i, available[i.id], _price(i, prices), sources.get(i.id), places.get(i.id))
        for i in ingredients
    ]


def _single_row(db: Session, user: User, ingredient: Ingredient) -> dict:
    available = _available(db, user)
    return _row(
        ingredient,
        available[ingredient.id],
        _price(ingredient, _unit_prices(db, user)),
        _sources(db, user).get(ingredient.id),
        _places(db, user, available).get(ingredient.id),
    )


def _ingredient(db: Session, user: User, ingredient_id: uuid.UUID) -> Ingredient:
    ingredient = db.scalar(
        select(Ingredient).where(Ingredient.id == ingredient_id, Ingredient.owner_id == user.id)
    )
    if ingredient is None:
        raise NotFoundError("Ingredient not found")
    return ingredient


def ingredient_detail(db: Session, user: User, ingredient_id: uuid.UUID) -> dict:
    """One ingredient: description, specs, lots with what is left, and history."""
    ingredient = _ingredient(db, user, ingredient_id)
    remaining = _lot_remaining(db, user, [ingredient.id])
    suppliers = _names(db, user, Supplier)
    locations = _names(db, user, InventoryLocation)
    lots = list(
        db.scalars(
            select(IngredientLot)
            .where(IngredientLot.owner_id == user.id, IngredientLot.ingredient_id == ingredient.id)
            .order_by(
                IngredientLot.purchase_date.desc().nulls_last(), IngredientLot.created_at.desc()
            )
        )
    )
    batches = {
        b.id: b.label for b in db.scalars(select(LabBatch).where(LabBatch.owner_id == user.id))
    }
    lot_codes = {lot.id: lot.lot_code for lot in lots}
    history = list(
        db.scalars(
            select(InventoryTransaction)
            .where(
                InventoryTransaction.owner_id == user.id,
                InventoryTransaction.ingredient_id == ingredient.id,
                InventoryTransaction.transaction_type.in_(
                    ("PURCHASE", "RETURN", "ADJUSTMENT", "CONSUMPTION", "WASTE")
                ),
            )
            .order_by(InventoryTransaction.created_at.desc())
            .limit(50)
        )
    )
    row = _single_row(db, user, ingredient)
    row["specs"] = {
        k: v
        for k, v in (ingredient.attributes or {}).items()
        if k in SPEC_KEYS.get(ingredient.category, ())
    }
    return {
        **row,
        "notes": ingredient.notes,
        "suppliers": sorted(suppliers.values(), key=str.lower),
        "all_locations": sorted(locations.values(), key=str.lower),
        "usual_source": suppliers.get(ingredient.supplier_id),
        "usual_location": locations.get(ingredient.location_id),
        "spec_keys": list(SPEC_KEYS.get(ingredient.category, ())),
        "lots": [
            {
                "id": lot.id,
                "lot_code": lot.lot_code,
                "supplier": suppliers.get(lot.supplier_id),
                "location": locations.get(lot.location_id or ingredient.location_id),
                "purchase_date": lot.purchase_date,
                "received_quantity": lot.received_quantity,
                "remaining": remaining.get(lot.id, ZERO),
                "cost": lot.cost,
                "best_by_date": lot.best_by_date,
                "hop_alpha_acid_percent": lot.hop_alpha_acid_percent,
                "yeast_manufactured_date": lot.yeast_manufactured_date,
                "yeast_expiration_date": lot.yeast_expiration_date,
                "notes": lot.notes,
            }
            for lot in lots
        ],
        "history": [
            {
                "at": t.created_at,
                "kind": t.transaction_type,
                "quantity": t.quantity,
                "lot_code": lot_codes.get(t.ingredient_lot_id),
                "batch": batches.get(t.reference_id)
                if t.reference_type == BATCH_REFERENCE
                else None,
                "batch_id": t.reference_id if t.reference_type == BATCH_REFERENCE else None,
                "note": t.note,
            }
            for t in history
        ],
    }


def _apply_specs(category: str, attributes: dict, specs: dict) -> dict:
    """Specs merged into what is there; blank removes one. Numbers are checked because
    recipe calculations read them."""
    allowed = set(SPEC_KEYS.get(category, ()))
    attributes = dict(attributes)
    for key, value in specs.items():
        if key not in allowed:
            raise DomainError(f"{key} is not a spec for this kind of ingredient", 422)
        value = (value or "").strip()
        if key in NUMERIC_SPECS and value:
            label = key.replace("_", " ").replace("percent", "%")
            try:
                number = Decimal(value)
            except ArithmeticError as exc:
                raise DomainError(f"{label} must be a number", 422) from exc
            if not number.is_finite():
                raise DomainError(f"{label} must be a number", 422)
            if number < 0 and not key.endswith("_temperature_c"):
                raise DomainError(f"{label} can't be negative", 422)
            if key.endswith("_percent") and number > 100:
                raise DomainError(f"{label} can't be over 100", 422)
            if key == "potential_ppg" and not 1 <= number <= 60:
                raise DomainError("potential must be between 1 and 60 ppg", 422)
            value = format(number.normalize(), "f")
        if value:
            attributes[key] = value[:200]
        elif key in ("potential_ppg", "alpha_acid_percent") and key in attributes:
            raise DomainError("Recipes need this number, so it can't be blank", 422)
        else:
            attributes.pop(key, None)
    return attributes


def create_ingredient(db: Session, user: User, command) -> dict:
    """A new library ingredient, with what is already on the shelf as its first lot."""
    name = command.name.strip()
    if not name:
        raise DomainError("Give the ingredient a name", 422)
    clash = db.scalar(
        select(Ingredient).where(
            Ingredient.owner_id == user.id, func.lower(Ingredient.name) == name.lower()
        )
    )
    if clash is not None:
        raise ConflictError(
            f"{clash.name} is already in your library. If this one is from another maker, "
            "put the brand in the name.",
            "INGREDIENT_EXISTS",
        )
    unit = FIXED_UNITS.get(command.category, command.unit)
    if unit is None:
        raise DomainError("Choose how it is measured", 422)
    attributes = _apply_specs(command.category, {}, command.specs)
    if command.category == "FERMENTABLE" and "potential_ppg" not in attributes:
        if "yield_percent" not in attributes:
            raise DomainError("Enter the potential (ppg) or the yield %; recipes need one", 422)
        potential = Decimal(attributes["yield_percent"]) * SUCROSE_PPG / 100
        attributes = _apply_specs(
            command.category, attributes, {"potential_ppg": str(potential.quantize(Decimal("0.1")))}
        )
    if command.category == "FERMENTABLE":
        attributes.setdefault("color_lovibond", "0")
    if command.category == "HOP" and "alpha_acid_percent" not in attributes:
        raise DomainError("Enter the alpha acid %; recipes need it for IBU", 422)
    supplier = _supplier(db, user, command.source)
    location = _location(db, user, command.location)
    ingredient = Ingredient(
        owner_id=user.id,
        name=name,
        category=command.category,
        manufacturer=(command.manufacturer or "").strip() or None,
        canonical_unit=unit,
        attributes=attributes,
        notes=(command.notes or "").strip() or None,
        supplier_id=supplier.id if supplier else None,
        location_id=location.id if location else None,
    )
    db.add(ingredient)
    db.flush()
    audit(db, user.id, "INGREDIENT_CREATED", "Ingredient", ingredient.id)
    if command.lot is not None:
        lot = command.lot.model_copy(
            update={
                "supplier": command.lot.supplier or command.source,
                "location": command.lot.location or command.location,
            }
        )
        _add_lot(db, user, ingredient, lot)
    db.commit()
    return ingredient_detail(db, user, ingredient.id)


def update_ingredient(db: Session, user: User, ingredient_id: uuid.UUID, command) -> dict:
    """Brand, source, storage place, description and specs."""
    ingredient = _ingredient(db, user, ingredient_id)
    attributes = _apply_specs(ingredient.category, ingredient.attributes or {}, command.specs or {})
    ingredient.attributes = attributes
    if "reorder_at" in command.model_fields_set:
        if command.reorder_at is None:
            attributes.pop(REORDER_AT, None)
        else:
            attributes[REORDER_AT] = format(command.reorder_at.normalize(), "f")
        ingredient.attributes = attributes
    if "manufacturer" in command.model_fields_set:
        ingredient.manufacturer = (command.manufacturer or "").strip()[:180] or None
    if "source" in command.model_fields_set:
        supplier = _supplier(db, user, command.source)
        ingredient.supplier_id = supplier.id if supplier else None
    if "location" in command.model_fields_set:
        location = _location(db, user, command.location)
        ingredient.location_id = location.id if location else None
    if "notes" in command.model_fields_set:
        ingredient.notes = (command.notes or "").strip()[:4000] or None
    audit(db, user.id, "INGREDIENT_UPDATED", "Ingredient", ingredient.id)
    db.commit()
    return ingredient_detail(db, user, ingredient.id)


def _by_name(db: Session, user: User, model, name: str | None, limit: int):
    """The brewer's supplier or storage place by that name (any case), made if new."""
    name = (name or "").strip()[:limit]
    if not name:
        return None
    row = db.scalar(
        select(model)
        .where(model.owner_id == user.id, func.lower(model.name) == name.lower())
        .order_by(model.created_at)
        .limit(1)
    )
    if row is None:
        row = model(owner_id=user.id, name=name)
        db.add(row)
        db.flush()
    return row


def _supplier(db: Session, user: User, name: str | None) -> Supplier | None:
    return _by_name(db, user, Supplier, name, 180)


def _location(db: Session, user: User, name: str | None) -> InventoryLocation | None:
    return _by_name(db, user, InventoryLocation, name, 160)


def _place_lot(ingredient: Ingredient, lot: IngredientLot, location) -> None:
    """The first place used becomes the ingredient's usual place; a lot only keeps its
    own when it is somewhere else, so moving the usual place moves the rest."""
    if location is not None and ingredient.location_id is None:
        ingredient.location_id = location.id
    own = location is not None and location.id != ingredient.location_id
    lot.location_id = location.id if own else None


def _free_lot_code(db: Session, user: User, day: date) -> str:
    stamp = day.isoformat()
    used = set(
        db.scalars(
            select(IngredientLot.lot_code).where(
                IngredientLot.owner_id == user.id, IngredientLot.lot_code.like(f"{stamp}%")
            )
        )
    )
    number = len(used) + 1
    while f"{stamp}-{number}" in used:
        number += 1
    return f"{stamp}-{number}"


def _add_lot(db: Session, user: User, ingredient: Ingredient, command) -> IngredientLot:
    """One lot and its PURCHASE in the ledger. Does not commit."""
    if command.hop_alpha_acid_percent is not None and ingredient.category != "HOP":
        raise DomainError("Alpha acid is only for hops", 422)
    supplier = _supplier(db, user, command.supplier)
    code = (command.lot_code or "").strip()
    if not code:
        code = _free_lot_code(db, user, command.purchase_date or utc_now().date())
    elif db.scalar(
        select(IngredientLot.id).where(
            IngredientLot.owner_id == user.id, IngredientLot.lot_code == code
        )
    ):
        raise DomainError(f"Lot code {code} is already used; give this lot its own code")
    lot = IngredientLot(
        owner_id=user.id,
        ingredient_id=ingredient.id,
        supplier_id=supplier.id if supplier else None,
        lot_code=code[:160],
        purchase_date=command.purchase_date,
        received_quantity=command.amount,
        unit=ingredient.canonical_unit,
        cost=command.cost,
        best_by_date=command.best_by_date,
        hop_alpha_acid_percent=command.hop_alpha_acid_percent,
        yeast_manufactured_date=command.yeast_manufactured_date,
        yeast_expiration_date=command.yeast_expiration_date,
        notes=command.notes,
    )
    _place_lot(ingredient, lot, _location(db, user, command.location))
    db.add(lot)
    db.flush()
    db.add(
        InventoryTransaction(
            owner_id=user.id,
            ingredient_id=ingredient.id,
            ingredient_lot_id=lot.id,
            transaction_type="PURCHASE",
            quantity=command.amount,
            unit=ingredient.canonical_unit,
            reference_type="IngredientLot",
            reference_id=lot.id,
            note="Received" + (f" from {supplier.name}" if supplier else ""),
        )
    )
    audit(db, user.id, "INGREDIENT_LOT_RECEIVED", "IngredientLot", lot.id)
    return lot


def receive_lot(db: Session, user: User, ingredient_id: uuid.UUID, command) -> dict:
    """A purchase as a lot: where from, what it cost, dates and quality notes."""
    ingredient = _ingredient(db, user, ingredient_id)
    _add_lot(db, user, ingredient, command)
    db.commit()
    return ingredient_detail(db, user, ingredient.id)


def record_purchase(db: Session, user: User, command) -> dict:
    """One shopping trip or order: every line becomes a lot, or none does."""
    for line in command.lines:
        ingredient = _ingredient(db, user, line.ingredient_id)
        received = line.model_copy(
            update={"supplier": command.supplier, "purchase_date": command.purchase_date}
        )
        try:
            _add_lot(db, user, ingredient, received)
        except DomainError as exc:
            db.rollback()
            raise DomainError(f"{ingredient.name}: {exc.message}", exc.status_code) from exc
    db.commit()
    return {
        "lines": len(command.lines),
        "total": sum((line.cost or ZERO for line in command.lines), ZERO),
    }


def options(db: Session, user: User) -> dict:
    """Known sources and storage places, and the fields each ingredient type has."""
    return {
        "suppliers": sorted(_names(db, user, Supplier).values(), key=str.lower),
        "locations": sorted(_names(db, user, InventoryLocation).values(), key=str.lower),
        "spec_keys": {category: list(keys) for category, keys in SPEC_KEYS.items()},
    }


def list_places(db: Session, user: User) -> list[dict]:
    """Storage places with how many in-stock ingredients are in each."""
    available = _available(db, user)
    counts: dict[str, int] = defaultdict(int)
    for ingredient_id, names in _places(db, user, available).items():
        if available[ingredient_id] > 0:
            for name in names:
                counts[name] += 1
    places = db.scalars(
        select(InventoryLocation)
        .where(InventoryLocation.owner_id == user.id)
        .order_by(func.lower(InventoryLocation.name))
    )
    return [{"id": p.id, "name": p.name, "in_stock": counts[p.name]} for p in places]


def _owned_place(db: Session, user: User, place_id: uuid.UUID) -> InventoryLocation:
    place = db.scalar(
        select(InventoryLocation).where(
            InventoryLocation.id == place_id, InventoryLocation.owner_id == user.id
        )
    )
    if place is None:
        raise NotFoundError("Storage place not found")
    return place


def _check_place_name(db: Session, user: User, name: str, other_than=None) -> str:
    name = name.strip()
    if not name:
        raise DomainError("Give the place a name", 422)
    clash = db.scalar(
        select(InventoryLocation.id).where(
            InventoryLocation.owner_id == user.id,
            func.lower(InventoryLocation.name) == name.lower(),
            InventoryLocation.id != (other_than or uuid.UUID(int=0)),
        )
    )
    if clash is not None:
        raise ConflictError(f"You already have a place called {name}")
    return name


def add_place(db: Session, user: User, name: str) -> list[dict]:
    db.add(InventoryLocation(owner_id=user.id, name=_check_place_name(db, user, name)))
    db.commit()
    return list_places(db, user)


def rename_place(db: Session, user: User, place_id: uuid.UUID, name: str) -> list[dict]:
    place = _owned_place(db, user, place_id)
    place.name = _check_place_name(db, user, name, place.id)
    db.commit()
    return list_places(db, user)


def remove_place(db: Session, user: User, place_id: uuid.UUID) -> list[dict]:
    """Stock kept there stays in stock, without a place."""
    place = _owned_place(db, user, place_id)
    moved = db.scalar(
        select(InventoryTransaction.id)
        .where(
            (InventoryTransaction.location_id == place.id)
            | (InventoryTransaction.destination_location_id == place.id)
        )
        .limit(1)
    )
    held = db.scalar(
        select(InventoryReservation.id).where(InventoryReservation.location_id == place.id).limit(1)
    )
    if moved or held:
        raise ConflictError("Stock history mentions this place, so rename it instead")
    for model in (Ingredient, IngredientLot):
        for row in db.scalars(
            select(model).where(model.owner_id == user.id, model.location_id == place.id)
        ):
            row.location_id = None
    db.flush()
    db.delete(place)
    db.commit()
    return list_places(db, user)


def update_lot(db: Session, user: User, lot_id: uuid.UUID, command) -> dict:
    """Quality notes and dates on a lot (amounts change only through the ledger)."""
    lot = db.scalar(
        select(IngredientLot).where(IngredientLot.id == lot_id, IngredientLot.owner_id == user.id)
    )
    if lot is None:
        raise NotFoundError("Lot not found")
    for key in command.model_fields_set:
        if key == "supplier":
            supplier = _supplier(db, user, command.supplier)
            lot.supplier_id = supplier.id if supplier else None
        elif key == "location":
            ingredient = _ingredient(db, user, lot.ingredient_id)
            _place_lot(ingredient, lot, _location(db, user, command.location))
        else:
            setattr(lot, key, getattr(command, key))
    audit(db, user.id, "INGREDIENT_LOT_UPDATED", "IngredientLot", lot.id)
    db.commit()
    return ingredient_detail(db, user, lot.ingredient_id)


def adjust_on_hand(
    db: Session,
    user: User,
    ingredient: Ingredient,
    quantity: Decimal,
    kind: str,
    note: str,
    reference_type: str = "StockPage",
) -> None:
    """Record a change of on-hand stock. Anything taken off comes from the oldest
    lots first, so lots stay right. Does not commit."""
    parts: list[tuple[IngredientLot | None, Decimal]] = [(None, quantity)]
    if quantity < 0:
        parts = [(lot, -part) for lot, part in _take(_open_lots(db, user, ingredient), -quantity)]
        shortfall = quantity - sum((part for _, part in parts), ZERO)
        if shortfall < 0:
            parts.append((None, shortfall))
    for lot, part in parts:
        db.add(
            InventoryTransaction(
                owner_id=user.id,
                ingredient_id=ingredient.id,
                ingredient_lot_id=lot.id if lot else None,
                transaction_type=kind,
                quantity=part,
                unit=ingredient.canonical_unit,
                reference_type=reference_type,
                note=note,
            )
        )
    db.flush()


def change_stock(db: Session, user: User, ingredient_id: uuid.UUID, command) -> dict:
    """mode "count": set on hand to the amount counted; mode "add": add a purchase.
    A count that is lower comes off the oldest lots first, so lots stay right."""
    ingredient = _ingredient(db, user, ingredient_id)
    current = _available(db, user, [ingredient.id])[ingredient.id]
    if command.mode == "add":
        kind, quantity, note = "PURCHASE", command.amount, command.note or "Bought"
    else:
        kind, quantity, note = "ADJUSTMENT", command.amount - current, command.note or "Counted"
    if quantity == 0:
        raise DomainError("Nothing to change: that is already the amount on hand")
    if command.mode == "add" and quantity <= 0:
        raise DomainError("Enter how much you bought")
    adjust_on_hand(db, user, ingredient, quantity, kind, note)
    audit(db, user.id, "STOCK_CHANGED", "Ingredient", ingredient.id, {"mode": kind})
    db.commit()
    return _single_row(db, user, ingredient)


def _batch_use(db: Session, user: User, batch_id: uuid.UUID) -> dict[tuple, Decimal]:
    """Net amount taken for this batch per (ingredient, lot), after any undo."""
    sign = case((InventoryTransaction.transaction_type == "CONSUMPTION", 1), else_=-1)
    rows = db.execute(
        select(
            InventoryTransaction.ingredient_id,
            InventoryTransaction.ingredient_lot_id,
            func.sum(InventoryTransaction.quantity * sign),
        )
        .where(
            InventoryTransaction.owner_id == user.id,
            InventoryTransaction.reference_type == BATCH_REFERENCE,
            InventoryTransaction.reference_id == batch_id,
        )
        .group_by(InventoryTransaction.ingredient_id, InventoryTransaction.ingredient_lot_id)
    )
    return {(ingredient_id, lot_id): Decimal(total or 0) for ingredient_id, lot_id, total in rows}


def _needs(db: Session, version_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[uuid.UUID, Decimal]]:
    """Per recipe version, the total of each ingredient over all its additions."""
    needs: dict = defaultdict(lambda: defaultdict(lambda: ZERO))
    for version_id, ingredient_id, amount in db.execute(
        select(
            RecipeIngredient.recipe_version_id,
            RecipeIngredient.ingredient_id,
            RecipeIngredient.amount,
        ).where(RecipeIngredient.recipe_version_id.in_(version_ids))
    ):
        needs[version_id][ingredient_id] += amount
    return needs


TYPE_ORDER = {"FERMENTABLE": 0, "ADJUNCT": 0, "HOP": 1, "YEAST": 2}


def _batch_needs(db: Session, batch: LabBatch) -> dict[uuid.UUID, Decimal]:
    """The batch's ingredients. On a split brew day the first fermenter takes the whole
    wort's grain and hops; each takes its share of what goes in after the boil."""
    if batch.wort_share is None:
        return _needs(db, [batch.recipe_version_id])[batch.recipe_version_id]
    needs: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    for ingredient_id, amount, use_stage in db.execute(
        select(
            RecipeIngredient.ingredient_id, RecipeIngredient.amount, RecipeIngredient.use_stage
        ).where(RecipeIngredient.recipe_version_id == batch.recipe_version_id)
    ):
        if in_fermenter(use_stage):
            needs[ingredient_id] += amount * batch.wort_share
        elif batch.brewed_with_id is None:
            needs[ingredient_id] += amount
    return needs


def _need_lines(needed: dict, rows: dict[uuid.UUID, dict]) -> list[dict]:
    """Needed against on hand, with what the missing part would cost at the last price."""
    lines = []
    for ingredient_id, amount in needed.items():
        row = rows[ingredient_id]
        short = max(ZERO, amount - max(row["on_hand"], ZERO))
        price = row["price_per_unit"]
        lines.append(
            {
                **row,
                "needed": amount,
                "short": short,
                "buy_cost": None if price is None else (short * price).quantize(Decimal("0.01")),
            }
        )
    lines.sort(key=lambda line: (TYPE_ORDER.get(line["category"], 3), -line["needed"]))
    return lines


def recipe_stock(db: Session, user: User, version_id: uuid.UUID) -> dict:
    """What a recipe needs, what is on hand and what to buy, before any batch exists."""
    version = get_owned_version(db, user, version_id)
    rows = {row["ingredient_id"]: row for row in list_stock(db, user)}
    return {"lines": _need_lines(_needs(db, [version.id])[version.id], rows)}


def brewable_recipes(db: Session, user: User) -> list[dict]:
    """The latest version of every recipe, fewest things to buy first, then best rated."""
    recipes = list_owned_recipes(db, user)
    needs = _needs(db, [version.id for _, version in recipes])
    rows = {row["ingredient_id"]: row for row in list_stock(db, user)}
    ratings = recipe_ratings(db, user)
    result = []
    for recipe, version in recipes:
        if version.id not in needs:
            continue
        lines = _need_lines(needs[version.id], rows)
        to_buy = [line for line in lines if line["short"] > 0]
        calc = version.calculation_outputs or {}
        rating = ratings.get(recipe.id)
        result.append(
            {
                "recipe_id": recipe.id,
                "version_id": version.id,
                "name": recipe.name,
                "style_name": version.style_name,
                "batch_size_liters": version.batch_size_liters,
                "color_srm": calc.get("color_srm_estimate"),
                "abv_percent": calc.get("abv_percent_estimate"),
                "rating": rating["stars"] if rating else None,
                "ingredients": len(lines),
                "to_buy": to_buy,
                "buy_cost": sum((line["buy_cost"] or ZERO for line in to_buy), ZERO),
                "unpriced": sum(1 for line in to_buy if line["buy_cost"] is None),
            }
        )
    result.sort(key=lambda r: (len(r["to_buy"]), -(r["rating"] or 0), r["name"].lower()))
    return result


def batch_stock(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    """What this batch's recipe needs against what is on hand: the shopping list,
    and once taken, which lots went into it."""
    batch = _owned_batch(db, user, batch_id)
    needed = _batch_needs(db, batch)
    ingredients = {
        i.id: i for i in db.scalars(select(Ingredient).where(Ingredient.id.in_(list(needed))))
    }
    available = _available(db, user, list(needed))
    used = _batch_use(db, user, batch.id)
    codes = {
        lot.id: lot.lot_code
        for lot in db.scalars(
            select(IngredientLot).where(
                IngredientLot.id.in_([lot for _, lot in used if lot is not None])
            )
        )
    }
    lines = []
    for ingredient_id, amount in needed.items():
        ingredient = ingredients[ingredient_id]
        taken_lots = [
            {"lot_code": codes.get(lot), "amount": part}
            for (ing, lot), part in used.items()
            if ing == ingredient_id and part > 0
        ]
        taken = sum((part["amount"] for part in taken_lots), ZERO)
        on_hand = available[ingredient_id]
        # Once taken, the batch's own share no longer counts as short.
        short = ZERO if taken > 0 else max(ZERO, amount - max(on_hand, ZERO))
        lines.append(
            {
                "ingredient_id": ingredient_id,
                "name": ingredient.name,
                "category": ingredient.category,
                "unit": ingredient.canonical_unit,
                "needed": amount,
                "on_hand": on_hand,
                "short": short,
                "taken": taken,
                "lots": [part for part in taken_lots if part["lot_code"]],
            }
        )
    lines.sort(key=lambda line: (TYPE_ORDER.get(line["category"], 3), -line["needed"]))
    return {"lines": lines, "taken": any(line["taken"] > 0 for line in lines)}


def take_for_batch(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    """Take the recipe's ingredients out of stock, oldest lot first, as much as
    is on hand of each. Each lot used is recorded against the batch."""
    _owned_batch(db, user, batch_id)
    current = batch_stock(db, user, batch_id)
    if current["taken"]:
        raise ConflictError("This batch's ingredients were already taken from stock")
    taken = 0
    for line in current["lines"]:
        amount = min(line["needed"], max(line["on_hand"], ZERO))
        if amount <= 0:
            continue
        ingredient = db.get(Ingredient, line["ingredient_id"])
        for lot, part in _take(_open_lots(db, user, ingredient), amount):
            db.add(
                InventoryTransaction(
                    owner_id=user.id,
                    ingredient_id=ingredient.id,
                    ingredient_lot_id=lot.id if lot else None,
                    transaction_type="CONSUMPTION",
                    quantity=part,
                    unit=line["unit"],
                    reference_type=BATCH_REFERENCE,
                    reference_id=batch_id,
                    note="Brewed",
                )
            )
        taken += 1
    if not taken:
        raise DomainError("None of this recipe's ingredients are in stock")
    audit(db, user.id, "STOCK_TAKEN_FOR_BATCH", "LabBatch", batch_id, {"ingredients": taken})
    db.commit()
    return batch_stock(db, user, batch_id)


def undo_take(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    """Put back what was taken for this batch, into the lots it came from."""
    _owned_batch(db, user, batch_id)
    used = _batch_use(db, user, batch_id)
    units = {
        i.id: i.canonical_unit
        for i in db.scalars(select(Ingredient).where(Ingredient.id.in_([i for i, _ in used])))
    }
    returned = 0
    for (ingredient_id, lot_id), amount in used.items():
        if amount <= 0:
            continue
        db.add(
            InventoryTransaction(
                owner_id=user.id,
                ingredient_id=ingredient_id,
                ingredient_lot_id=lot_id,
                transaction_type="RETURN",
                quantity=amount,
                unit=units[ingredient_id],
                reference_type=BATCH_REFERENCE,
                reference_id=batch_id,
                note="Undo: put back",
            )
        )
        returned += 1
    if not returned:
        raise ConflictError("Nothing was taken from stock for this batch")
    audit(db, user.id, "STOCK_RETURNED_FOR_BATCH", "LabBatch", batch_id)
    db.commit()
    return batch_stock(db, user, batch_id)
