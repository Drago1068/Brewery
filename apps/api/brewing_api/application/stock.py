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
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from brewing_api.application.errors import ConflictError, DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.application.lab import _owned_batch
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.inventory.models import InventoryReservation, InventoryTransaction
from brewing_api.domain.recipes.models import RecipeIngredient

ZERO = Decimal("0")
BATCH_REFERENCE = "LabBatch"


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


def list_stock(db: Session, user: User) -> list[dict]:
    """Every ingredient with what is on hand (zero for ones never stocked)."""
    available = _available(db, user)
    ingredients = db.scalars(
        select(Ingredient)
        .where(Ingredient.owner_id == user.id)
        .order_by(Ingredient.category, Ingredient.name)
    )
    return [
        {
            "ingredient_id": ingredient.id,
            "name": ingredient.name,
            "category": ingredient.category,
            "unit": ingredient.canonical_unit,
            "on_hand": available[ingredient.id],
        }
        for ingredient in ingredients
    ]


def _ingredient(db: Session, user: User, ingredient_id: uuid.UUID) -> Ingredient:
    ingredient = db.scalar(
        select(Ingredient).where(Ingredient.id == ingredient_id, Ingredient.owner_id == user.id)
    )
    if ingredient is None:
        raise NotFoundError("Ingredient not found")
    return ingredient


def change_stock(db: Session, user: User, ingredient_id: uuid.UUID, command) -> dict:
    """mode "count": set on hand to the amount counted; mode "add": add a purchase."""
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
    transaction = InventoryTransaction(
        owner_id=user.id,
        ingredient_id=ingredient.id,
        transaction_type=kind,
        quantity=quantity,
        unit=ingredient.canonical_unit,
        reference_type="StockPage",
        note=note,
    )
    db.add(transaction)
    db.flush()
    audit(db, user.id, "STOCK_CHANGED", "InventoryTransaction", transaction.id, {"mode": kind})
    db.commit()
    return {
        "ingredient_id": ingredient.id,
        "name": ingredient.name,
        "category": ingredient.category,
        "unit": ingredient.canonical_unit,
        "on_hand": current + quantity,
    }


def _batch_use(db: Session, user: User, batch_id: uuid.UUID) -> dict[uuid.UUID, Decimal]:
    """Net amount taken from stock for this batch, per ingredient (after any undo)."""
    sign = case((InventoryTransaction.transaction_type == "CONSUMPTION", 1), else_=-1)
    rows = db.execute(
        select(InventoryTransaction.ingredient_id, func.sum(InventoryTransaction.quantity * sign))
        .where(
            InventoryTransaction.owner_id == user.id,
            InventoryTransaction.reference_type == BATCH_REFERENCE,
            InventoryTransaction.reference_id == batch_id,
        )
        .group_by(InventoryTransaction.ingredient_id)
    )
    return {ingredient_id: Decimal(total or 0) for ingredient_id, total in rows}


def batch_stock(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    """What this batch's recipe needs against what is on hand: the shopping list."""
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
    lines = []
    for ingredient_id, amount in needed.items():
        ingredient = ingredients[ingredient_id]
        taken = used.get(ingredient_id, ZERO)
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
            }
        )
    order = {"FERMENTABLE": 0, "HOP": 1, "YEAST": 2}
    lines.sort(key=lambda line: (order.get(line["category"], 3), -line["needed"]))
    return {"lines": lines, "taken": any(line["taken"] > 0 for line in lines)}


def take_for_batch(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    """Take the recipe's ingredients out of stock, as much as is on hand of each."""
    _owned_batch(db, user, batch_id)
    current = batch_stock(db, user, batch_id)
    if current["taken"]:
        raise ConflictError("This batch's ingredients were already taken from stock")
    taken = 0
    for line in current["lines"]:
        amount = min(line["needed"], max(line["on_hand"], ZERO))
        if amount <= 0:
            continue
        db.add(
            InventoryTransaction(
                owner_id=user.id,
                ingredient_id=line["ingredient_id"],
                transaction_type="CONSUMPTION",
                quantity=amount,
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
    """Put back what was taken for this batch."""
    _owned_batch(db, user, batch_id)
    used = _batch_use(db, user, batch_id)
    units = {
        i.id: i.canonical_unit
        for i in db.scalars(select(Ingredient).where(Ingredient.id.in_(list(used))))
    }
    returned = 0
    for ingredient_id, amount in used.items():
        if amount <= 0:
            continue
        db.add(
            InventoryTransaction(
                owner_id=user.id,
                ingredient_id=ingredient_id,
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
