import uuid
from datetime import date
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field

from brewing_api.application import stock as service
from brewing_api.application.beersmith_upload import import_library_upload
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["stock"])


class StockChange(BaseModel):
    """count: set on hand to this amount; add: a purchase of this amount.
    In the ingredient's own unit (g, L or each)."""

    mode: Literal["count", "add"]
    amount: Decimal = Field(ge=0, le=Decimal("10000000"))
    note: str | None = Field(default=None, max_length=200)


class IngredientUpdate(BaseModel):
    manufacturer: str | None = Field(default=None, max_length=180)
    notes: str | None = Field(default=None, max_length=4000)
    specs: dict[str, str | None] = Field(default_factory=dict, max_length=20)
    # Low-stock alert level in the ingredient's own unit; null removes it.
    reorder_at: Decimal | None = Field(default=None, ge=0, le=Decimal("10000000"))


class LotReceive(BaseModel):
    """A purchase. amount is in the ingredient's own unit (g, L or each);
    cost is the total paid for the lot."""

    amount: Decimal = Field(gt=0, le=Decimal("10000000"))
    supplier: str | None = Field(default=None, max_length=180)
    lot_code: str | None = Field(default=None, max_length=160)
    purchase_date: date | None = None
    cost: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000"))
    best_by_date: date | None = None
    hop_alpha_acid_percent: Decimal | None = Field(default=None, ge=0, le=100)
    yeast_manufactured_date: date | None = None
    yeast_expiration_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)


class LotUpdate(BaseModel):
    supplier: str | None = Field(default=None, max_length=180)
    purchase_date: date | None = None
    cost: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000"))
    best_by_date: date | None = None
    hop_alpha_acid_percent: Decimal | None = Field(default=None, ge=0, le=100)
    yeast_manufactured_date: date | None = None
    yeast_expiration_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)


class UploadedFile(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1, max_length=36_000_000)


class BeerSmithUpload(BaseModel):
    files: list[UploadedFile] = Field(min_length=1, max_length=8)


@router.post("/stock/beersmith-import")
def beersmith_import(command: BeerSmithUpload, db: Db, user: CurrentUser) -> dict:
    """BeerSmith's ingredient library and inventory amounts, from Grain/Hops/Yeast/Misc.bsmx
    or a backup .zip. Amounts changed in BeerSmith since the last import are counted in."""
    return import_library_upload(db, user, command.files)


@router.get("/stock")
def list_stock(db: Db, user: CurrentUser) -> list[dict]:
    return service.list_stock(db, user)


@router.get("/stock/{ingredient_id}")
def ingredient_detail(ingredient_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    return service.ingredient_detail(db, user, ingredient_id)


@router.patch("/stock/{ingredient_id}")
def update_ingredient(
    ingredient_id: uuid.UUID, command: IngredientUpdate, db: Db, user: CurrentUser
) -> dict:
    return service.update_ingredient(db, user, ingredient_id, command)


@router.post("/stock/{ingredient_id}/lots", status_code=201)
def receive_lot(ingredient_id: uuid.UUID, command: LotReceive, db: Db, user: CurrentUser) -> dict:
    return service.receive_lot(db, user, ingredient_id, command)


@router.patch("/stock/lots/{lot_id}")
def update_lot(lot_id: uuid.UUID, command: LotUpdate, db: Db, user: CurrentUser) -> dict:
    return service.update_lot(db, user, lot_id, command)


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
