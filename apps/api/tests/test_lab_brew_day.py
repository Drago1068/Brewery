from pathlib import Path

import pytest
from importers.beersmith import load_recipes
from sqlalchemy import select

from brewing_api.application.beersmith_import import import_beersmith_recipes
from brewing_api.application.lab_brew_day import amount_text, build_steps
from brewing_api.domain.identity.models import User
from brewing_api.domain.recipes.models import Recipe, RecipeVersion
from brewing_api.platform.database import SessionLocal

SAMPLE = Path(__file__).parent / "fixtures" / "beersmith_sample.bsmx"


@pytest.fixture
def imported():
    with SessionLocal() as db:
        user = User(username="brewday-import", password_hash="not-used", is_active=True)
        db.add(user)
        db.commit()
        import_beersmith_recipes(db, user, load_recipes(SAMPLE))
        version = db.scalar(
            select(RecipeVersion)
            .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
            .where(Recipe.name == "Sample’s Hazy IPA", Recipe.owner_id == user.id)
        )
        yield db, version


def test_steps_follow_the_brew_day_in_order(imported):
    db, version = imported
    steps = build_steps(db, version)
    sections = [s.section for s in steps]
    # Sections never go backwards.
    order = ["Mash", "Boil", "Whirlpool", "Fermenter", "Later"]
    assert [order.index(x) for x in sections] == sorted(order.index(x) for x in sections)
    keys = [s.key for s in steps]
    for key in ("strike", "mash-in", "mash-0", "pre-boil-gravity", "boil", "og", "volume", "pitch"):
        assert key in keys
    readings = {s.reading for s in steps if s.reading}
    assert readings == {
        "mash_temperature_c",
        "mash_ph",
        "pre_boil_volume_liters",
        "pre_boil_gravity",
        "og",
        "fermenter_volume_liters",
    }


def test_boil_additions_count_down(imported):
    db, version = imported
    steps = build_steps(db, version)
    boil = [s for s in steps if s.at_minutes_left is not None]
    assert boil, "sample has boil hops"
    lefts = [s.at_minutes_left for s in boil]
    assert lefts == sorted(lefts, reverse=True)
    assert all(s.items for s in boil)


def test_amounts_read_in_us_units():
    from decimal import Decimal

    assert amount_text(Decimal("56.699"), "g", "HOP") == "2 oz"
    assert amount_text(Decimal("4535.9237"), "g", "FERMENTABLE") == "10 lb"
    assert amount_text(Decimal("9.3553"), "g", "WATER_ADDITION") == "9.4 g"
    assert amount_text(Decimal("1"), "each", "YEAST") == "1 pkg"


def _batch(client, recipe_payload):
    version = client.post("/api/v1/recipes", json=recipe_payload).json()["version_id"]
    return client.post(
        "/api/v1/lab/batches", json={"recipe_version_id": version, "label": "Brew day"}
    ).json()["id"]


def test_progress_and_readings_feed_the_batch(authenticated_client, recipe_payload):
    client = authenticated_client
    batch = _batch(client, recipe_payload)
    url = f"/api/v1/lab/batches/{batch}/brew-day"
    checklist = client.get(url).json()
    assert checklist["steps"][0]["key"] == "strike"

    started = client.put(f"{url}/strike", json={"action": "start"}).json()
    strike = started["steps"][0]
    assert strike["started_at"] and strike["done_at"] is None

    done = client.put(f"{url}/strike", json={"action": "done"}).json()
    assert done["steps"][0]["done_at"]

    undone = client.put(f"{url}/strike", json={"action": "undo"}).json()
    assert undone["steps"][0]["started_at"] is None and undone["steps"][0]["done_at"] is None

    assert client.put(f"{url}/og", json={"action": "record", "value": "1.061"}).status_code == 200
    client.put(f"{url}/volume", json={"action": "record", "value": "21.5"})
    client.put(f"{url}/pre-boil-gravity", json={"action": "record", "value": "1.049"})
    client.put(f"{url}/mash-ph", json={"action": "record", "value": "5.32"})

    detail = client.get(f"/api/v1/lab/batches/{batch}").json()
    assert detail["batch"]["og"] == "1.0610"
    assert detail["batch"]["brew_date"]
    rows = {row["metric"]: row for row in detail["planned_vs_actual"]["rows"]}
    assert rows["og"]["actual"] == "1.0610"
    assert rows["mash_ph"]["status"] == "ok"  # target 5.30
    assert rows["pre_boil_gravity"]["actual"] == "1.049"

    og_step = next(s for s in client.get(url).json()["steps"] if s["key"] == "og")
    assert og_step["reading"]["value"] == "1.0610"


def test_bad_readings_and_steps_are_refused(authenticated_client, recipe_payload):
    client = authenticated_client
    batch = _batch(client, recipe_payload)
    url = f"/api/v1/lab/batches/{batch}/brew-day"
    assert client.put(f"{url}/og", json={"action": "record", "value": "1.5"}).status_code == 400
    assert client.put(f"{url}/og", json={"action": "record", "value": "abc"}).status_code == 400
    assert client.put(f"{url}/strike", json={"action": "record", "value": "1"}).status_code == 400
    assert client.put(f"{url}/nope", json={"action": "done"}).status_code == 400
    assert client.put(f"{url}/strike", json={"action": "fly"}).status_code == 422


def test_other_users_cannot_see_the_checklist(authenticated_client, recipe_payload, client):
    batch = _batch(authenticated_client, recipe_payload)
    from fastapi.testclient import TestClient

    from brewing_api.main import app

    stranger = TestClient(app)
    assert stranger.get(f"/api/v1/lab/batches/{batch}/brew-day").status_code == 401
