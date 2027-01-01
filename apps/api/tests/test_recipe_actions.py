"""Copy, edit-as-new-version and delete on recipes (Brewfather/BeerSmith pattern)."""

from decimal import Decimal

import pytest

from tests.test_phase2_core import create_foundation

API = "/api/v1"


@pytest.fixture
def design(authenticated_client):
    equipment, _location, (malt, hop, yeast) = create_foundation(authenticated_client)
    response = authenticated_client.post(
        f"{API}/recipe-designs",
        json={
            "name": "House Pale",
            "equipment_profile_id": equipment["id"],
            "batch_size_liters": "20",
            "style_name": "American Pale Ale",
            "ingredients": [
                {"ingredient_id": malt["id"], "amount": "4500", "unit": "g", "use_stage": "MASH"},
                {
                    "ingredient_id": hop["id"],
                    "amount": "30",
                    "unit": "g",
                    "use_stage": "BOIL",
                    "timing_minutes": 60,
                },
                {
                    "ingredient_id": yeast["id"],
                    "amount": "1",
                    "unit": "each",
                    "use_stage": "FERMENTATION",
                },
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _lines(body):
    return [
        {k: line[k] for k in ("ingredient_id", "amount", "unit", "use_stage", "timing_minutes")}
        for line in body["ingredients"]
    ]


def test_edit_saves_next_version_and_leaves_old_one_alone(authenticated_client, design):
    lines = _lines(design)
    lines[1]["amount"] = "60"  # double the bittering hop
    response = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "More bittering", "ingredients": lines},
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["version_number"] == 2
    assert created["recipe_id"] == design["recipe_id"]

    new = authenticated_client.get(f"{API}/recipe-designs/{created['version_id']}").json()
    old = authenticated_client.get(f"{API}/recipe-designs/{design['version_id']}").json()
    assert new["change_note"] == "More bittering"
    assert Decimal(new["calculations"]["ibu_estimate"]) > Decimal(
        old["calculations"]["ibu_estimate"]
    )
    assert old["calculations"] == design["calculations"]
    assert new["style_name"] == "American Pale Ale"

    versions = authenticated_client.get(f"{API}/recipes/{design['recipe_id']}/versions").json()
    assert [v["version_number"] for v in versions] == [2, 1]
    listed = authenticated_client.get(f"{API}/recipes").json()
    assert listed[0]["version_number"] == 2
    assert listed[0]["version_count"] == 2
    assert listed[0]["ibu"] == new["calculations"]["ibu_estimate"]


def test_edit_from_an_older_version_still_numbers_after_the_newest(authenticated_client, design):
    url = f"{API}/recipe-versions/{design['version_id']}/new-version"
    body = {"change_note": "x", "ingredients": _lines(design)}
    assert authenticated_client.post(url, json=body).json()["version_number"] == 2
    assert authenticated_client.post(url, json=body).json()["version_number"] == 3


def test_edit_needs_a_change_note(authenticated_client, design):
    response = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "", "ingredients": _lines(design)},
    )
    assert response.status_code == 422


def test_copy_makes_a_separate_recipe(authenticated_client, design):
    response = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/copy", json={}
    )
    assert response.status_code == 201, response.text
    copy = authenticated_client.get(f"{API}/recipe-designs/{response.json()['version_id']}").json()
    assert copy["recipe_id"] != design["recipe_id"]
    assert copy["name"] == "House Pale (copy)"
    assert copy["version_number"] == 1
    assert len(copy["ingredients"]) == 3
    assert copy["calculations"] == design["calculations"]
    assert len(authenticated_client.get(f"{API}/recipes").json()) == 2


def test_delete_unbrewed_recipe(authenticated_client, design):
    authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "v2", "ingredients": _lines(design)},
    )
    response = authenticated_client.delete(f"{API}/recipes/{design['recipe_id']}")
    assert response.status_code == 204, response.text
    assert authenticated_client.get(f"{API}/recipes").json() == []
    assert (
        authenticated_client.get(f"{API}/recipe-designs/{design['version_id']}").status_code == 404
    )


def test_brewed_recipe_cannot_be_deleted(authenticated_client, design):
    batch = authenticated_client.post(
        f"{API}/lab/batches",
        json={"recipe_version_id": design["version_id"], "label": "Batch 1"},
    )
    assert batch.status_code == 201, batch.text
    response = authenticated_client.delete(f"{API}/recipes/{design['recipe_id']}")
    assert response.status_code == 409
    assert "brewed" in response.text
    versions = authenticated_client.get(f"{API}/recipes/{design['recipe_id']}/versions").json()
    assert versions[0]["brewed"] is True


def test_delete_one_version(authenticated_client, design):
    created = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "try", "ingredients": _lines(design)},
    ).json()
    response = authenticated_client.delete(f"{API}/recipe-versions/{created['version_id']}")
    assert response.status_code == 200, response.text
    assert response.json()["next_version_id"] == design["version_id"]
    only = authenticated_client.delete(f"{API}/recipe-versions/{design['version_id']}")
    assert only.status_code == 409


def test_actions_are_owner_only(authenticated_client, design):
    from brewing_api.application.auth import password_hash
    from brewing_api.domain.identity.models import User
    from brewing_api.platform.database import SessionLocal

    with SessionLocal() as db:
        db.add(User(username="other", password_hash=password_hash.hash("other-password-123")))
        db.commit()
    login = authenticated_client.post(
        f"{API}/auth/login", json={"username": "other", "password": "other-password-123"}
    )
    assert login.status_code == 200, login.text
    authenticated_client.headers["X-CSRF-Token"] = login.json()["csrf_token"]
    assert authenticated_client.delete(f"{API}/recipes/{design['recipe_id']}").status_code == 404
    assert (
        authenticated_client.post(f"{API}/recipe-versions/{design['version_id']}/copy", json={})
    ).status_code == 404


def test_save_as_a_new_name_makes_a_separate_recipe(authenticated_client, design):
    original = authenticated_client.get(f"/api/v1/recipe-designs/{design['version_id']}").json()
    response = authenticated_client.post(
        f"/api/v1/recipe-versions/{design['version_id']}/new-version",
        json={
            "change_note": "OG 1.050 to 1.060",
            "new_recipe_name": " Hazy Cousin ",
            "style_name": "Hazy IPA",
            "ingredients": _lines(original),
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["version_number"] == 1
    assert created["recipe_id"] != original["recipe_id"]
    saved = authenticated_client.get(f"/api/v1/recipe-designs/{created['version_id']}").json()
    assert (saved["name"], saved["style_name"]) == ("Hazy Cousin", "Hazy IPA")
    after = authenticated_client.get(f"/api/v1/recipe-designs/{design['version_id']}").json()
    assert after == original
    versions = authenticated_client.get(f"/api/v1/recipes/{original['recipe_id']}/versions")
    assert len(versions.json()) == 1
