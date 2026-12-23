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
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient, IngredientLot, Supplier
from brewing_api.domain.inventory.models import InventoryReservation, InventoryTransaction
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
    "WATER_ADDITION": ("use_for",),
    "MISCELLANEOUS": ("use_for",),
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
}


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


def _row(ingredient: Ingredient, on_hand: Decimal, price: Decimal | None) -> dict:
    attributes = ingredient.attributes or {}
    return {
        "ingredient_id": ingredient.id,
        "name": ingredient.name,
        "category": ingredient.category,
        "unit": ingredient.canonical_unit,
        "on_hand": on_hand,
        "manufacturer": ingredient.manufacturer,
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
    return [_row(i, available[i.id], _price(i, prices)) for i in ingredients]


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
    on_hand = _available(db, user, [ingredient.id])[ingredient.id]
    remaining = _lot_remaining(db, user, [ingredient.id])
    suppliers = {
        s.id: s.name for s in db.scalars(select(Supplier).where(Supplier.owner_id == user.id))
    }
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
    row = _row(ingredient, on_hand, _price(ingredient, _unit_prices(db, user)))
    row["specs"] = {
        k: v
        for k, v in (ingredient.attributes or {}).items()
        if k in SPEC_KEYS.get(ingredient.category, ())
    }
    return {
        **row,
        "notes": ingredient.notes,
        "suppliers": sorted(set(suppliers.values()), key=str.lower),
        "spec_keys": list(SPEC_KEYS.get(ingredient.category, ())),
        "lots": [
            {
                "id": lot.id,
                "lot_code": lot.lot_code,
                "supplier": suppliers.get(lot.supplier_id),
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


def update_ingredient(db: Session, user: User, ingredient_id: uuid.UUID, command) -> dict:
    """Brand, description and specs. Specs merge into what is there; blank removes one."""
    ingredient = _ingredient(db, user, ingredient_id)
    allowed = set(SPEC_KEYS.get(ingredient.category, ()))
    attributes = dict(ingredient.attributes or {})
    for key, value in (command.specs or {}).items():
        if key not in allowed:
            raise DomainError(f"{key} is not a spec for this kind of ingredient", 422)
        value = (value or "").strip()
        if key in NUMERIC_SPECS and value:
            try:
                number = Decimal(value)
            except ArithmeticError as exc:
                raise DomainError(f"{key.replace('_', ' ')} must be a number", 422) from exc
            if number < 0:
                raise DomainError(f"{key.replace('_', ' ')} can't be negative", 422)
            value = format(number.normalize(), "f")
        if value:
            attributes[key] = value[:200]
        elif key in ("potential_ppg", "alpha_acid_percent"):
            raise DomainError("Recipes need this number, so it can't be blank", 422)
        else:
            attributes.pop(key, None)
    ingredient.attributes = attributes
    if "reorder_at" in command.model_fields_set:
        if command.reorder_at is None:
            attributes.pop(REORDER_AT, None)
        else:
            attributes[REORDER_AT] = format(command.reorder_at.normalize(), "f")
        ingredient.attributes = attributes
    if "manufacturer" in command.model_fields_set:
        ingredient.manufacturer = (command.manufacturer or "").strip()[:180] or None
    if "notes" in command.model_fields_set:
        ingredient.notes = (command.notes or "").strip()[:4000] or None
    audit(db, user.id, "INGREDIENT_UPDATED", "Ingredient", ingredient.id)
    db.commit()
    return ingredient_detail(db, user, ingredient.id)


def _supplier(db: Session, user: User, name: str | None) -> Supplier | None:
    name = (name or "").strip()[:180]
    if not name:
        return None
    supplier = db.scalar(
        select(Supplier).where(Supplier.owner_id == user.id, Supplier.name == name)
    )
    if supplier is None:
        supplier = Supplier(owner_id=user.id, name=name)
        db.add(supplier)
        db.flush()
    return supplier


def receive_lot(db: Session, user: User, ingredient_id: uuid.UUID, command) -> dict:
    """A purchase as a lot: where from, what it cost, dates and quality notes."""
    ingredient = _ingredient(db, user, ingredient_id)
    if command.hop_alpha_acid_percent is not None and ingredient.category != "HOP":
        raise DomainError("Alpha acid is only for hops", 422)
    supplier = _supplier(db, user, command.supplier)
    code = (command.lot_code or "").strip()
    if not code:
        stamp = (command.purchase_date or utc_now().date()).isoformat()
        count = db.scalar(
            select(func.count())
            .select_from(IngredientLot)
            .where(IngredientLot.owner_id == user.id, IngredientLot.lot_code.like(f"{stamp}%"))
        )
        code = f"{stamp}-{count + 1}"
    if db.scalar(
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
    db.commit()
    return ingredient_detail(db, user, ingredient.id)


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
    return _row(ingredient, current + quantity, _price(ingredient, _unit_prices(db, user)))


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


def batch_stock(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    """What this batch's recipe needs against what is on hand: the shopping list,
    and once taken, which lots went into it."""
    batch = _owned_batch(db, user, batch_id)
    needed: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
    for line in db.scalars(
        select(RecipeIngredient).where(
            RecipeIngredient.recipe_version_id == batch.recipe_version_id
        )
    ):
        needed[line.ingredient_id] += line.amount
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
    order = {"FERMENTABLE": 0, "HOP": 1, "YEAST": 2}
    lines.sort(key=lambda line: (order.get(line["category"], 3), -line["needed"]))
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
