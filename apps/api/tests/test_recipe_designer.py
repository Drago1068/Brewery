"""Recipe editor parity with BeerSmith: live preview numbers, new recipes with process
tabs, attenuation override and scaling as a new version."""

from decimal import Decimal

from tests.test_recipe_actions import _lines, design  # noqa: F401
from tests.test_recipe_process import PROCESS

API = "/api/v1"


def _preview(client, design, **extra):  # noqa: F811
    body = {
        "equipment_profile_id": design["equipment_profile_id"],
        "batch_size_liters": "20",
        "boil_duration_minutes": 60,
        "source_version_id": design["version_id"],
        "ingredients": _lines(design),
        **extra,
    }
    response = client.post(f"{API}/recipe-calculations/preview", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_preview_matches_the_saved_numbers(authenticated_client, design):  # noqa: F811
    result = _preview(
        authenticated_client, design, apparent_attenuation="0.75", style_name="American Pale Ale"
    )
    saved = design["calculations"]
    for key in ("og", "fg_estimate", "ibu_estimate", "color_srm_estimate"):
        assert result["outputs"][key] == saved[key], key
    malt, hop, yeast = result["lines"]
    assert malt["percent"] == "100.0" and Decimal(malt["gravity_points"]) > 0
    assert Decimal(hop["ibu"]) == Decimal(saved["ibu_estimate"]).quantize(Decimal("0.1"))
    assert yeast == {"percent": None, "gravity_points": None, "ibu": None}
    assert Decimal(result["outputs"]["bu_gu"]) > 0
    assert result["style"]["name"] == "American Pale Ale"
    assert result["style"]["ranges"]["og"][0] is not None


def test_preview_follows_unsaved_changes(authenticated_client, design):  # noqa: F811
    base = _preview(authenticated_client, design)
    lines = _lines(design)
    lines[1]["amount"] = "60"
    more = _preview(authenticated_client, design, ingredients=lines, apparent_attenuation="0.85")
    assert Decimal(more["outputs"]["ibu_estimate"]) > Decimal(base["outputs"]["ibu_estimate"])
    assert Decimal(more["outputs"]["fg_estimate"]) < Decimal(base["outputs"]["fg_estimate"])


def test_preview_without_grain_explains_instead_of_failing(authenticated_client, design):  # noqa: F811
    hops_only = [line for line in _lines(design) if line["use_stage"] != "MASH"]
    result = _preview(authenticated_client, design, ingredients=hops_only, style_name="Nope")
    assert result["outputs"] is None
    assert "fermentable" in result["message"]
    assert result["style"] is None


def test_new_recipe_saves_process_tabs(authenticated_client, design):  # noqa: F811
    response = authenticated_client.post(
        f"{API}/recipe-designs",
        json={
            "name": "Fresh Saison",
            "equipment_profile_id": design["equipment_profile_id"],
            "batch_size_liters": "38",
            "style_name": "Saison",
            "apparent_attenuation": "0.88",
            "ingredients": _lines(design),
            **{k: v for k, v in PROCESS.items() if k != "target_mash_ph"},
        },
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created["version_number"] == 1
    process = created["process"]
    assert [step["name"] for step in process["mash"]["steps"]][0] == "Protein rest"
    assert process["fermentation"]["profile"] == "Ale, two stage"
    assert process["carbonation"]["volumes"] == "2.6"
    assert process["water"]["profile_name"] == "Hoppy"


def test_attenuation_override_saves_with_the_version(authenticated_client, design):  # noqa: F811
    response = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={
            "change_note": "Drier yeast",
            "apparent_attenuation": "0.82",
            "ingredients": _lines(design),
        },
    )
    assert response.status_code == 201, response.text
    new = authenticated_client.get(f"{API}/recipe-designs/{response.json()['version_id']}").json()
    assert new["calculations"]["apparent_attenuation_assumption"] == "0.82"
    assert Decimal(new["calculations"]["fg_estimate"]) < Decimal(
        design["calculations"]["fg_estimate"]
    )


def test_scale_saves_next_version_with_a_note(authenticated_client, design):  # noqa: F811
    response = authenticated_client.post(
        f"{API}/recipe-designs/{design['version_id']}/clone", json={"target_batch_liters": "40"}
    )
    assert response.status_code == 200, response.text
    scaled = response.json()
    assert scaled["version_number"] == 2
    assert scaled["change_note"].startswith("Scaled to 10.6 gal (40.0 L)")
    assert Decimal(scaled["ingredients"][0]["amount"]) > Decimal(design["ingredients"][0]["amount"])
    assert abs(
        Decimal(scaled["calculations"]["og"]) - Decimal(design["calculations"]["og"])
    ) < Decimal("0.003")
