import uuid
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from brewing_api.application import stock as service
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["stock"])


class StockChange(BaseModel):
    """count: set on hand to this amount; add: a purchase of this amount.
    In the ingredient's own unit (g, L or each)."""

    mode: Literal["count", "add"]
    amount: Decimal = Field(ge=0, le=Decimal("10000000"))
    note: str | None = Field(default=None, max_length=200)


@router.get("/stock")
def list_stock(db: Db, user: CurrentUser) -> list[dict]:
    return service.list_stock(db, user)


@router.post("/stock/{ingredient_id}")
def change_stock(ingredient_id: uuid.UUID, command: StockChange, db: Db, user: CurrentUser) -> dict:
    return service.change_stock(db, user, ingredient_id, command)


@router.get("/lab/batches/{batch_id}/stock")
def batch_stock(batch_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    """The recipe's ingredients against what is on hand (the shopping list)."""
    return service.batch_stock(db, user, batch_id)


@router.post("/lab/batches/{batch_id}/stock/take")
def take_for_batch(batch_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    return service.take_for_batch(db, user, batch_id)


@router.post("/lab/batches/{batch_id}/stock/undo")
def undo_take(batch_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    return service.undo_take(db, user, batch_id)
