"""Recipe process sections (mash, fermentation, carbonation, starter, water),
built-in BJCP style ranges and the default equipment profile."""

from decimal import Decimal
from pathlib import Path

from importers.beersmith import load_recipes
from sqlalchemy import select

from brewing_api.application.beersmith_import import import_beersmith_recipes
from brewing_api.application.style_library import find_style, style_names
from brewing_api.domain.identity.models import User
from brewing_api.domain.recipes.models import RecipeProcessDetail
from brewing_api.platform.database import SessionLocal
from tests.test_phase2_core import equipment_payload
from tests.test_recipe_actions import _lines, design  # noqa: F401

API = "/api/v1"
FIXTURES = Path(__file__).parent / "fixtures"

PROCESS = {
    "target_mash_ph": "5.35",
    "mash_steps": [
        {"name": "Protein rest", "temperature_c": "50", "minutes": 15},
        {"name": "Saccharification", "temperature_c": "67", "minutes": 60},
        {"name": "Mash out", "temperature_c": "76", "minutes": 10},
    ],
    "fermentation": {
        "profile": "Ale, two stage",
        "steps": [
            {"name": "Primary", "days": "7", "temperature_c": "19", "end_temperature_c": "21"},
            {"name": "Conditioning", "days": "14", "temperature_c": "2"},
        ],
    },
    "carbonation": {"method": "keg", "volumes": "2.6", "temperature_c": "3"},
    "yeast_starter": {
        "yeast_form": "liquid",
        "packs": "1",
        "cells_per_pack_billion": "100",
        "package_date": "2026-12-01",
        "use_starter": True,
        "starter_liters": "1.5",
        "stir_plate": True,
    },
    "water": {
        "profile_name": "Hoppy",
        "target": {"calcium": "110", "sulfate": "250", "chloride": "50"},
        "source_name": "Tap",
        "source": {"calcium": "12", "sodium": "28", "bicarbonate": "40"},
    },
}


def test_built_in_styles_cover_belgian_single_and_old_names():
    single = find_style("Belgian Single")
    assert (single.guide, single.code) == ("BJCP 2021", "26A")
    assert single.og_min == Decimal("1.044")
    assert find_style("Trappist Single", "BJCP 2015").name == "Trappist Single"
    assert find_style("Trappist Single").name == "Belgian Single"
    assert find_style("New England IPA", "BJCP 2015").code == "21B"
    assert find_style("New England IPA").name == "Hazy IPA"
    assert find_style("kolsch").name == "Kölsch"
    assert find_style("Imperial IPA").name == "Double IPA"
    assert find_style("Red IPA").srm_min == Decimal("11")
    assert find_style("Martian Ale") is None
    names = [s["name"] for s in style_names()]
    assert "Belgian Single" in names and "Hazy IPA" in names


def test_checks_use_built_in_ranges_without_imported_styles(authenticated_client, design):  # noqa: F811
    lines = _lines(design)
    response = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "Belgian", "style_name": "Belgian Single", "ingredients": lines},
    )
    checks = authenticated_client.get(
        f"{API}/recipe-versions/{response.json()['version_id']}/checks"
    ).json()
    assert checks["style"]["name"] == "Belgian Single"
    assert checks["style"]["source"] == "built-in"
    assert checks["style"]["ranges"]["srm"] == ["3", "5"]
    assert not any(f["check"] == "style" for f in checks["findings"])
    assert {f["check"] for f in checks["findings"]} >= {"og", "ibu", "srm"}


def test_process_sections_save_with_the_new_version(authenticated_client, design):  # noqa: F811
    assert design["process"]["fermentation"] is None
    response = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "Process", "ingredients": _lines(design), **PROCESS},
    )
    assert response.status_code == 201, response.text
    new = authenticated_client.get(f"{API}/recipe-designs/{response.json()['version_id']}").json()
    process = new["process"]
    assert [s["name"] for s in process["mash"]["steps"]] == [
        "Protein rest",
        "Saccharification",
        "Mash out",
    ]
    assert process["mash"]["ph"] == "5.35"
    assert process["fermentation"]["steps"][0]["end_temperature_c"] == "21"
    assert process["carbonation"] == {
        "method": "keg",
        "volumes": "2.600",
        "temperature_c": "3",
        "primer": None,
    }
    assert process["yeast_starter"]["starter_liters"] == "1.5"
    assert process["yeast_starter"]["package_date"] == "2026-12-01"
    assert process["water"]["target"]["sulfate"] == "250"
    assert process["equipment"]["name"] == "Pilot System"
    # Strike temperature now follows the first mash step (50 C), not the old 66.67 C.
    assert Decimal(new["calculations"]["strike_temperature_c"]) < Decimal(
        design["calculations"]["strike_temperature_c"]
    )
    old = authenticated_client.get(f"{API}/recipe-designs/{design['version_id']}").json()
    assert old["process"]["fermentation"] is None

    # A later edit that leaves the sections out keeps them; a copy keeps them too.
    again = authenticated_client.post(
        f"{API}/recipe-versions/{new['version_id']}/new-version",
        json={"change_note": "Hops only", "ingredients": _lines(new)},
    ).json()
    kept = authenticated_client.get(f"{API}/recipe-designs/{again['version_id']}").json()
    assert kept["process"] == process
    copied = authenticated_client.post(f"{API}/recipe-versions/{new['version_id']}/copy", json={})
    assert copied.status_code in (200, 201), copied.text
    copy = authenticated_client.get(f"{API}/recipe-designs/{copied.json()['version_id']}").json()
    assert copy["process"]["water"] == process["water"]


def test_edit_can_switch_equipment(authenticated_client, design):  # noqa: F811
    bigger = authenticated_client.post(
        f"{API}/equipment-profiles",
        json={**equipment_payload("Big Kettle"), "brewhouse_efficiency": "0.85"},
    ).json()
    response = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={
            "change_note": "New kettle",
            "ingredients": _lines(design),
            "equipment_profile_id": bigger["id"],
        },
    )
    new = authenticated_client.get(f"{API}/recipe-designs/{response.json()['version_id']}").json()
    assert new["process"]["equipment"]["name"] == "Big Kettle"
    assert Decimal(new["calculations"]["og"]) > Decimal(design["calculations"]["og"])


def test_default_equipment_profile(authenticated_client, design):  # noqa: F811
    profiles = authenticated_client.get(f"{API}/equipment-profiles").json()
    assert [(p["name"], p["is_default"], p["recipe_count"]) for p in profiles] == [
        ("Pilot System", True, 1)
    ]
    other = authenticated_client.post(
        f"{API}/equipment-profiles", json=equipment_payload("10 gal cooler")
    ).json()
    assert other["is_default"] is False
    duplicate = authenticated_client.post(
        f"{API}/equipment-profiles", json=equipment_payload("10 gal cooler")
    )
    assert duplicate.status_code == 409
    changed = authenticated_client.patch(
        f"{API}/equipment-profiles/{other['id']}",
        json={"is_default": True, "boil_off_liters_per_hour": "4.5"},
    )
    assert changed.status_code == 200, changed.text
    assert Decimal(changed.json()["boil_off_liters_per_hour"]) == Decimal("4.5")
    profiles = authenticated_client.get(f"{API}/equipment-profiles").json()
    assert [(p["name"], p["is_default"]) for p in profiles] == [
        ("10 gal cooler", True),
        ("Pilot System", False),
    ]
    clash = authenticated_client.patch(
        f"{API}/equipment-profiles/{other['id']}", json={"name": "Pilot System"}
    )
    assert clash.status_code == 409


def test_beersmith_import_brings_process_details_and_backfills():
    recipes = load_recipes(FIXTURES / "beersmith_sample.bsmx")
    with SessionLocal() as db:
        user = User(username="process", password_hash="not-used", is_active=True)
        db.add(user)
        db.commit()
        import_beersmith_recipes(db, user, recipes)
        details = list(db.scalars(select(RecipeProcessDetail)))
        assert details
        # Recipes imported before this existed: drop details, re-import fills them in.
        for row in details:
            db.delete(row)
        db.commit()
        report = import_beersmith_recipes(db, user, recipes)
        assert report.recipes_imported == 0
        assert report.process_details_added == len(details)
        again = import_beersmith_recipes(db, user, recipes)
        assert again.process_details_added == 0


def test_fingerprint_ignores_the_newly_parsed_sections():
    """Recipes imported before process details existed must still match on re-import."""
    from dataclasses import replace

    from brewing_api.application.beersmith_import import content_fingerprint

    recipe = load_recipes(FIXTURES / "beersmith_sample.bsmx")[0]
    bare = replace(recipe, fermentation=None, carbonation=None, starter=None, target_water=None)
    assert content_fingerprint(recipe) == content_fingerprint(bare)
    assert content_fingerprint(recipe) != content_fingerprint(replace(recipe, notes="changed"))
