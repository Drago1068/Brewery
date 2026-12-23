"""Storage places, sources, new ingredients, purchases, to-buy lists and recipe stars."""

from decimal import Decimal

from test_phase2_core import create_foundation
from test_stock import API, _batch


def _row(client, ingredient_id):
    return next(r for r in client.get(f"{API}/stock").json() if r["ingredient_id"] == ingredient_id)


def test_new_grain_with_first_lot(authenticated_client):
    client = authenticated_client
    created = client.post(
        f"{API}/stock/ingredients",
        json={
            "name": "Golden Promise",
            "category": "FERMENTABLE",
            "manufacturer": "Simpsons",
            "source": "MoreBeer",
            "location": "Garage shelf",
            "specs": {"yield_percent": "80", "color_lovibond": "2.4", "origin": "Scotland"},
            "lot": {"amount": "25000", "cost": "62.50"},
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["unit"] == "g"
    assert body["specs"]["potential_ppg"] == "36.8"  # 80% of sucrose's 46
    assert (body["manufacturer"], body["source"]) == ("Simpsons", "MoreBeer")
    assert body["locations"] == ["Garage shelf"]
    assert Decimal(body["on_hand"]) == 25000
    assert body["lots"][0]["supplier"] == "MoreBeer"
    assert body["lots"][0]["location"] == "Garage shelf"

    again = client.post(
        f"{API}/stock/ingredients",
        json={"name": "golden promise", "category": "FERMENTABLE", "specs": {}},
    )
    assert again.status_code == 409


def test_new_ingredient_needs_what_recipes_read(authenticated_client):
    client = authenticated_client

    def create(**body):
        return client.post(f"{API}/stock/ingredients", json=body)

    assert create(name="X", category="FERMENTABLE").status_code == 422
    assert create(name="X", category="HOP").status_code == 422
    assert create(name="X", category="MISCELLANEOUS").status_code == 422  # unit is a choice
    over = create(name="X", category="HOP", specs={"alpha_acid_percent": "120"})
    assert over.status_code == 422
    wrong = create(name="X", category="YEAST", specs={"alpha_acid_percent": "12"})
    assert wrong.status_code == 422
    assert client.get(f"{API}/stock").json() == []  # nothing half-saved

    acid = create(
        name="Lactic acid", category="WATER_ADDITION", unit="L", specs={"strength_percent": "88"}
    )
    assert acid.status_code == 201, acid.text
    assert acid.json()["unit"] == "L"
    assert create(name="Kveik", category="YEAST", unit="g").json()["unit"] == "each"


def test_moving_the_usual_place_moves_lots_without_their_own(authenticated_client):
    client = authenticated_client
    _equipment, _location, (_malt, hop, _yeast) = create_foundation(client)
    lots = f"{API}/stock/{hop['id']}/lots"
    client.post(lots, json={"amount": "100", "location": "Freezer", "supplier": "Yakima"})
    client.post(lots, json={"amount": "50", "location": "Fridge"})
    row = _row(client, hop["id"])
    assert row["locations"] == ["Freezer", "Fridge"]
    assert row["source"] == "Yakima"

    moved = client.patch(
        f"{API}/stock/{hop['id']}", json={"location": "Chest freezer", "source": "Hop farm"}
    ).json()
    assert moved["locations"] == ["Chest freezer", "Fridge"]
    assert moved["source"] == "Hop farm"
    fridge = next(lot for lot in moved["lots"] if lot["location"] == "Fridge")
    back = client.patch(f"{API}/stock/lots/{fridge['id']}", json={"location": "chest freezer"})
    assert back.json()["locations"] == ["Chest freezer"]


def test_places_rename_and_remove(authenticated_client):
    client = authenticated_client
    _equipment, _location, (malt, _hop, _yeast) = create_foundation(client)
    client.post(f"{API}/stock/{malt['id']}/lots", json={"amount": "1000", "location": "Shelf"})
    places = {p["name"]: p for p in client.get(f"{API}/stock/places").json()}
    assert places["Shelf"]["in_stock"] == 1
    assert places["Grain Room"]["in_stock"] == 0
    url = f"{API}/stock/places/{places['Shelf']['id']}"
    assert client.patch(url, json={"name": "grain room"}).status_code == 409
    assert client.patch(url, json={"name": "Top shelf"}).status_code == 200
    assert _row(client, malt["id"])["locations"] == ["Top shelf"]
    assert client.delete(url).status_code == 200
    row = _row(client, malt["id"])
    assert row["locations"] == []
    assert Decimal(row["on_hand"]) == 1000


def test_purchase_is_all_or_nothing(authenticated_client):
    client = authenticated_client
    _equipment, _location, (malt, hop, _yeast) = create_foundation(client)
    purchase = {
        "supplier": "MoreBeer",
        "purchase_date": "2026-12-20",
        "lines": [
            {"ingredient_id": malt["id"], "amount": "25000", "cost": "60", "location": "Shelf"},
            {"ingredient_id": hop["id"], "amount": "454", "cost": "21.50", "lot_code": "H1"},
        ],
    }
    saved = client.post(f"{API}/stock/purchases", json=purchase)
    assert saved.status_code == 201, saved.text
    assert Decimal(saved.json()["total"]) == Decimal("81.50")
    assert _row(client, hop["id"])["source"] == "MoreBeer"

    refused = client.post(f"{API}/stock/purchases", json=purchase)  # H1 is taken
    assert refused.status_code == 400
    assert "Cascade" in refused.json()["detail"]
    assert Decimal(_row(client, malt["id"])["on_hand"]) == 25000


def test_recipe_to_buy_and_brewable(authenticated_client):
    client = authenticated_client
    batch, malt, hop, yeast = _batch(client)
    client.post(f"{API}/stock/{malt['id']}/lots", json={"amount": "9000", "cost": "18"})
    client.post(f"{API}/stock/{hop['id']}/lots", json={"amount": "40", "cost": "4"})
    listed = client.get(f"{API}/recipe-versions/{batch['recipe_version_id']}/stock").json()
    lines = {line["name"]: line for line in listed["lines"]}
    assert Decimal(lines["Pale Malt"]["short"]) == 0
    assert Decimal(lines["Cascade"]["needed"]) == 50
    assert Decimal(lines["Cascade"]["short"]) == 10
    assert Decimal(lines["Cascade"]["buy_cost"]) == 1
    assert lines["US-05"]["buy_cost"] is None

    [recipe] = client.get(f"{API}/stock/brewable").json()
    assert [line["name"] for line in recipe["to_buy"]] == ["Cascade", "US-05"]
    assert recipe["unpriced"] == 1
    client.post(f"{API}/stock/{hop['id']}", json={"mode": "add", "amount": "10"})
    client.post(f"{API}/stock/{yeast['id']}", json={"mode": "add", "amount": "2"})
    assert client.get(f"{API}/stock/brewable").json()[0]["to_buy"] == []


def test_recipe_stars_average_batches(authenticated_client):
    client = authenticated_client
    batch, *_ = _batch(client)
    recipe = client.get(f"{API}/recipes").json()[0]
    assert recipe["rating"] is None
    sheet = {
        "tasted_on": "2026-12-20",
        "taster": "Judge",
        "aroma_score": 9,
        "appearance_score": 3,
        "flavor_score": 15,
        "mouthfeel_score": 4,
        "overall_score": 7,
    }
    client.post(f"{API}/lab/batches/{batch['id']}/tastings", json=sheet)  # 38/50
    assert client.get(f"{API}/recipes").json()[0]["rating"] == 3.8
    client.patch(f"{API}/lab/batches/{batch['id']}", json={"rating": 5})
    assert client.get(f"{API}/recipes").json()[0]["rating"] == 4.4
    second = client.post(
        f"{API}/lab/batches",
        json={"recipe_version_id": batch["recipe_version_id"], "label": "B2"},
    ).json()
    client.patch(f"{API}/lab/batches/{second['id']}", json={"rating": 2})
    rating = client.get(f"{API}/recipes/{recipe['id']}/rating").json()
    assert rating["stars"] == 3.2
    assert {b["label"]: b["stars"] for b in rating["batches"]} == {"B1": 4.4, "B2": 2.0}
    assert client.get(f"{API}/recipes").json()[0]["rated_batches"] == 2


def test_other_brewers_stock_is_out_of_reach(authenticated_client):
    from brewing_api.application.auth import password_hash
    from brewing_api.domain.identity.models import User
    from brewing_api.domain.ingredients.models import Ingredient
    from brewing_api.domain.inventory.models import InventoryLocation
    from brewing_api.platform.database import SessionLocal

    with SessionLocal() as db:
        other = User(username="other", password_hash=password_hash.hash("another-password"))
        db.add(other)
        db.flush()
        place = InventoryLocation(owner_id=other.id, name="Their room")
        malt = Ingredient(
            owner_id=other.id, name="Theirs", category="FERMENTABLE", canonical_unit="g"
        )
        db.add_all([place, malt])
        db.commit()
        place_id, malt_id = place.id, malt.id
    client = authenticated_client
    assert client.get(f"{API}/stock/places").json() == []
    assert client.delete(f"{API}/stock/places/{place_id}").status_code == 404
    bought = {"lines": [{"ingredient_id": str(malt_id), "amount": "1"}]}
    assert client.post(f"{API}/stock/purchases", json=bought).status_code == 404
