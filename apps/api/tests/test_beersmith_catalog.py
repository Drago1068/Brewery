"""BeerSmith ingredient library import, on a small synthetic library (never real data)."""

from decimal import Decimal

import pytest
from sqlalchemy import select

from brewing_api.application.beersmith_catalog import import_beersmith_catalog
from brewing_api.application.stock import ingredient_detail
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.platform.database import SessionLocal

GRAIN = """<Grain><Data>
<Grain><F_G_NAME>Test Pale Malt</F_G_NAME><F_G_SUPPLIER>Test Maltings</F_G_SUPPLIER>
<F_G_ORIGIN>US</F_G_ORIGIN><F_G_COLOR>2.0</F_G_COLOR><F_G_YIELD>80.0</F_G_YIELD>
<F_G_PROTEIN>11.5</F_G_PROTEIN><F_G_INVENTORY>800.0</F_G_INVENTORY><F_G_PRICE>0.1</F_G_PRICE>
<F_G_NOTES>Base malt for\x0b pale ales.</F_G_NOTES></Grain>
<Grain><F_G_NAME>Never Bought Crystal</F_G_NAME>
<F_G_COLOR>60.0</F_G_COLOR><F_G_YIELD>74.0</F_G_YIELD></Grain>
</Data></Grain>
<Grain><F_G_NAME>Test Pale Malt</F_G_NAME><F_G_INVENTORY>700.0</F_G_INVENTORY></Grain>"""
HOPS = """<Hops><Data>
<Hops><F_H_NAME>Test Hop</F_H_NAME><F_H_ORIGIN>US</F_H_ORIGIN><F_H_ALPHA>12.5</F_H_ALPHA>
<F_H_BETA>4.0</F_H_BETA><F_H_INVENTORY>16.0</F_H_INVENTORY><F_H_PRICE>1.5</F_H_PRICE></Hops>
</Data></Hops>"""


@pytest.fixture
def db_user():
    with SessionLocal() as db:
        user = User(username="catalog", password_hash="not-used", is_active=True)
        db.add(user)
        db.commit()
        yield db, user


def test_library_import_adds_specs_and_opening_lots_once(db_user, tmp_path):
    db, user = db_user
    (tmp_path / "Grain.bsmx").write_text(GRAIN)
    (tmp_path / "Hops.bsmx").write_text(HOPS)

    report = import_beersmith_catalog(db, user, tmp_path)
    db.commit()
    assert report.ingredients_created == 3
    assert report.opening_lots == 2
    assert report.inventory_value == Decimal("104.00")  # 50 lb x $0.10/oz + 16 oz x $1.50
    assert any("Yeast.bsmx" in warning for warning in report.warnings)

    malt = db.scalar(
        select(Ingredient).where(
            Ingredient.owner_id == user.id, Ingredient.name == "Test Pale Malt"
        )
    )
    detail = ingredient_detail(db, user, malt.id)
    assert detail["manufacturer"] == "Test Maltings"
    assert detail["specs"]["protein_percent"] == "11.5"
    assert "pale ales" in detail["notes"]
    assert len(detail["lots"]) == 1
    assert detail["lots"][0]["supplier"] == "Test Maltings"
    assert round(Decimal(detail["on_hand"])) == 22680  # 800 oz in grams
    assert detail["suppliers"] == ["Test Maltings"]

    again = import_beersmith_catalog(db, user, tmp_path)
    assert (again.ingredients_created, again.opening_lots) == (0, 0)


def _malt(db, user):
    return db.scalar(
        select(Ingredient).where(
            Ingredient.owner_id == user.id, Ingredient.name == "Test Pale Malt"
        )
    )


def test_reimport_follows_beersmith_amounts_but_keeps_app_changes(db_user, tmp_path):
    from brewing_api.application.stock import adjust_on_hand

    db, user = db_user
    (tmp_path / "Grain.bsmx").write_text(GRAIN)
    import_beersmith_catalog(db, user, tmp_path)
    malt = _malt(db, user)
    assert malt.attributes["beersmith_inventory"] == "22679.6185"

    # Brewing in the app uses 5 kg; BeerSmith's file still says 800 oz, so it stays used.
    adjust_on_hand(db, user, malt, Decimal("-5000"), "ADJUSTMENT", "used on brew day")
    db.commit()
    again = import_beersmith_catalog(db, user, tmp_path)
    assert again.inventory_updated == 0
    assert round(Decimal(ingredient_detail(db, user, malt.id)["on_hand"])) == 17680

    # BeerSmith now has 100 oz: the app is counted to it, and no second opening lot appears.
    (tmp_path / "Grain.bsmx").write_text(
        GRAIN.replace("<F_G_INVENTORY>800.0", "<F_G_INVENTORY>100.0")
    )
    changed = import_beersmith_catalog(db, user, tmp_path)
    assert (changed.inventory_updated, changed.opening_lots) == (1, 0)
    detail = ingredient_detail(db, user, malt.id)
    assert round(Decimal(detail["on_hand"])) == 2835
    assert len(detail["lots"]) == 1

    # Used up in BeerSmith: counted to zero.
    (tmp_path / "Grain.bsmx").write_text(GRAIN.replace("<F_G_INVENTORY>800.0", "<F_G_INVENTORY>0"))
    assert import_beersmith_catalog(db, user, tmp_path).inventory_updated == 1
    assert Decimal(ingredient_detail(db, user, malt.id)["on_hand"]) == 0


def test_older_imports_are_counted_to_the_new_file(db_user, tmp_path):
    db, user = db_user
    (tmp_path / "Grain.bsmx").write_text(GRAIN)
    import_beersmith_catalog(db, user, tmp_path)
    malt = _malt(db, user)
    # As an import made before amounts were remembered would have left it.
    malt.attributes = {k: v for k, v in malt.attributes.items() if k != "beersmith_inventory"}
    db.commit()
    (tmp_path / "Grain.bsmx").write_text(
        GRAIN.replace("<F_G_INVENTORY>800.0", "<F_G_INVENTORY>400.0")
    )
    report = import_beersmith_catalog(db, user, tmp_path)
    assert (report.inventory_updated, report.opening_lots) == (1, 0)
    assert round(Decimal(ingredient_detail(db, user, malt.id)["on_hand"])) == 11340


def test_stock_beersmith_no_longer_lists_is_cleared_unless_bought_here(db_user, tmp_path):
    from brewing_api.domain.ingredients.models import IngredientLot

    db, user = db_user
    (tmp_path / "Grain.bsmx").write_text(GRAIN)
    (tmp_path / "Hops.bsmx").write_text(HOPS)
    import_beersmith_catalog(db, user, tmp_path)
    hop = db.scalar(
        select(Ingredient).where(Ingredient.owner_id == user.id, Ingredient.name == "Test Hop")
    )
    # Test Hop was also bought in the app, so it stays; the malt is gone from BeerSmith.
    db.add(
        IngredientLot(
            owner_id=user.id,
            ingredient_id=hop.id,
            lot_code="Shop bag",
            received_quantity=Decimal("100"),
            unit="g",
        )
    )
    db.commit()
    (tmp_path / "Grain.bsmx").write_text("<Grain><Data></Data></Grain>")
    (tmp_path / "Hops.bsmx").write_text("<Hops><Data></Data></Hops>")
    report = import_beersmith_catalog(db, user, tmp_path)
    assert report.inventory_cleared == 1
    assert Decimal(ingredient_detail(db, user, _malt(db, user).id)["on_hand"]) == 0
    assert Decimal(ingredient_detail(db, user, hop.id)["on_hand"]) > 0
