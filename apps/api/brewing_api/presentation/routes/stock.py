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
    source: str | None = Field(default=None, max_length=180)
    location: str | None = Field(default=None, max_length=160)
    # Low-stock alert level in the ingredient's own unit; null removes it.
    reorder_at: Decimal | None = Field(default=None, ge=0, le=Decimal("10000000"))


class LotReceive(BaseModel):
    """A purchase. amount is in the ingredient's own unit (g, L or each);
    cost is the total paid for the lot."""

    amount: Decimal = Field(gt=0, le=Decimal("10000000"))
    supplier: str | None = Field(default=None, max_length=180)
    location: str | None = Field(default=None, max_length=160)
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
    location: str | None = Field(default=None, max_length=160)
    purchase_date: date | None = None
    cost: Decimal | None = Field(default=None, ge=0, le=Decimal("1000000"))
    best_by_date: date | None = None
    hop_alpha_acid_percent: Decimal | None = Field(default=None, ge=0, le=100)
    yeast_manufactured_date: date | None = None
    yeast_expiration_date: date | None = None
    notes: str | None = Field(default=None, max_length=4000)


class IngredientNew(BaseModel):
    """A library ingredient; `lot` is what is already on the shelf."""

    name: str = Field(min_length=1, max_length=180)
    category: Literal["FERMENTABLE", "HOP", "YEAST", "MISCELLANEOUS", "WATER_ADDITION"]
    unit: Literal["g", "L", "each"] | None = None
    manufacturer: str | None = Field(default=None, max_length=180)
    source: str | None = Field(default=None, max_length=180)
    location: str | None = Field(default=None, max_length=160)
    notes: str | None = Field(default=None, max_length=4000)
    specs: dict[str, str | None] = Field(default_factory=dict, max_length=20)
    lot: LotReceive | None = None


class PurchaseLine(LotReceive):
    ingredient_id: uuid.UUID


class Purchase(BaseModel):
    supplier: str | None = Field(default=None, max_length=180)
    purchase_date: date | None = None
    lines: list[PurchaseLine] = Field(min_length=1, max_length=100)


class PlaceName(BaseModel):
    name: str = Field(min_length=1, max_length=160)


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


@router.get("/stock/options")
def options(db: Db, user: CurrentUser) -> dict:
    return service.options(db, user)


@router.post("/stock/ingredients", status_code=201)
def create_ingredient(command: IngredientNew, db: Db, user: CurrentUser) -> dict:
    return service.create_ingredient(db, user, command)


@router.post("/stock/purchases", status_code=201)
def record_purchase(command: Purchase, db: Db, user: CurrentUser) -> dict:
    return service.record_purchase(db, user, command)


@router.get("/stock/places")
def list_places(db: Db, user: CurrentUser) -> list[dict]:
    return service.list_places(db, user)


@router.post("/stock/places", status_code=201)
def add_place(command: PlaceName, db: Db, user: CurrentUser) -> list[dict]:
    return service.add_place(db, user, command.name)


@router.patch("/stock/places/{place_id}")
def rename_place(place_id: uuid.UUID, command: PlaceName, db: Db, user: CurrentUser) -> list[dict]:
    return service.rename_place(db, user, place_id, command.name)


@router.delete("/stock/places/{place_id}")
def remove_place(place_id: uuid.UUID, db: Db, user: CurrentUser) -> list[dict]:
    return service.remove_place(db, user, place_id)


@router.get("/stock/brewable")
def brewable_recipes(db: Db, user: CurrentUser) -> list[dict]:
    """The brewer's recipes ranked by how little there is to buy."""
    return service.brewable_recipes(db, user)


@router.get("/recipe-versions/{version_id}/stock")
def recipe_stock(version_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    return service.recipe_stock(db, user, version_id)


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
