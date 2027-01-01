"""Plus and minus on the recipe numbers: what moves, what is held, and when it stops."""

from decimal import Decimal

import pytest

from tests.test_phase2_core import create_foundation, ingredient_payload

API = "/api/v1/recipe-calculations"


@pytest.fixture
def body(authenticated_client):
    equipment, _location, (malt, hop, yeast) = create_foundation(authenticated_client)
    crystal = authenticated_client.post(
        "/api/v1/ingredients",
        json=ingredient_payload(
            "Crystal 40", "FERMENTABLE", "g", {"potential_ppg": "34", "color_lovibond": "40"}
        ),
    ).json()

    def line(item, amount, use, minutes=None):
        return {
            "ingredient_id": item["id"],
            "amount": amount,
            "unit": item["canonical_unit"],
            "use_stage": use,
            "timing_minutes": minutes,
        }

    return {
        "equipment_profile_id": equipment["id"],
        "batch_size_liters": "20",
        "apparent_attenuation": "0.76",
        "mash_temperature_c": "66.67",
        "ingredients": [
            line(malt, "6000", "MASH"),
            line(crystal, "300", "MASH"),
            line(hop, "60", "BOIL", 60),
            line(hop, "40", "WHIRLPOOL", 20),
            line(hop, "100", "DRY_HOP"),
            line(yeast, "1", "FERMENTATION"),
        ],
    }


def _numbers(client, body):
    request = {k: v for k, v in body.items() if k != "mash_temperature_c"}
    outputs = client.post(f"{API}/preview", json=request).json()["outputs"]
    return {key: Decimal(outputs[key]) for key in outputs if outputs[key] is not None}


def _post(client, body, *steps):
    return client.post(f"{API}/adjust", json={**body, "steps": list(steps)})


def _move(client, body, *steps):
    """The answer, and the numbers a preview of the new recipe gives: they must agree."""
    response = _post(client, body, *steps)
    assert response.status_code == 200, response.text
    result = response.json()
    lines = [
        {**line, "amount": amount or line["amount"]}
        for line, amount in zip(body["ingredients"], result["amounts"], strict=True)
    ]
    after = _numbers(
        client,
        {**body, "ingredients": lines, "apparent_attenuation": result["apparent_attenuation"]},
    )
    assert after == {k: Decimal(v) for k, v in result["outputs"].items() if v is not None}
    return result, after


def _near(value, expected, within="0.0002"):
    return abs(value - Decimal(expected)) <= Decimal(within)


@pytest.mark.parametrize("target", ["1.080", "1.060"])
def test_og_scales_all_grain_and_holds_ibu(authenticated_client, body, target):
    before = _numbers(authenticated_client, body)
    result, after = _move(authenticated_client, body, {"metric": "og", "value": target})
    assert _near(after["og"], target)
    assert _near(after["ibu_estimate"], before["ibu_estimate"], "0.05")
    malt, crystal, bittering, whirlpool, dry, yeast = result["amounts"]
    assert _near(Decimal(malt) / Decimal(crystal), 20, "0.001")
    assert bittering is not None
    assert whirlpool is dry is yeast is None


def test_ibu_moves_only_the_bittering_hop(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    result, after = _move(authenticated_client, body, {"metric": "ibu", "value": "50"})
    assert _near(after["ibu_estimate"], 50, "0.01")
    assert after["og"] == before["og"]
    assert [amount is not None for amount in result["amounts"]] == [0, 0, 1, 0, 0, 0]

    # With only late hops left, those move; dry hops never do.
    body["ingredients"].pop(2)
    result, _after = _move(authenticated_client, body, {"metric": "ibu", "value": "3"})
    assert [amount is not None for amount in result["amounts"]] == [0, 0, 1, 0, 0]


def test_color_swaps_color_malt_for_base_malt_at_the_same_og(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    result, after = _move(authenticated_client, body, {"metric": "srm", "value": "12"})
    assert _near(after["color_srm_estimate"], 12, "0.002")
    assert _near(after["og"], before["og"], "0.000001")
    assert Decimal(result["amounts"][0]) < 6000
    assert Decimal(result["amounts"][1]) > 300

    # Base malt has color too, so a very pale target stops short and says so.
    result, after = _move(authenticated_client, body, {"metric": "srm", "value": "2"})
    assert after["color_srm_estimate"] > 2
    assert "can't take it any lower" in result["changes"][0]["explanation"]

    body["ingredients"].pop(1)
    response = _post(authenticated_client, body, {"metric": "srm", "value": "12"})
    assert response.status_code == 422
    assert "no color malt" in response.json()["detail"]


def test_fg_moves_the_mash_and_attenuation_within_the_mash_range(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    target = before["fg_estimate"] - Decimal("0.001")
    result, after = _move(authenticated_client, body, {"metric": "fg", "value": str(target)})
    assert _near(after["fg_estimate"], target)
    assert after["og"] == before["og"]
    assert set(result["amounts"]) == {None}
    assert Decimal("64") < Decimal(result["mash_temperature_c"]) < Decimal("66.67")

    low = {"metric": "fg", "value": "1.002"}
    result, _after = _move(authenticated_client, body, low)
    assert _near(Decimal(result["mash_temperature_c"]), "64.44", "0.01")  # 148 F
    assert "as far as the mash goes" in result["changes"][0]["explanation"]
    for mash, words in (("64.44", "The mash is at 148 F"), (None, "Set a mash temperature")):
        response = _post(authenticated_client, {**body, "mash_temperature_c": mash}, low)
        assert response.status_code == 422
        assert words in response.json()["detail"]


def test_steps_run_in_order(authenticated_client, body):
    steps = [{"metric": "abv", "value": "6"}, {"metric": "ibu", "value": "40"}]
    result, after = _move(authenticated_client, body, *steps)
    assert _near(after["abv_percent_estimate"], 6, "0.002")
    assert _near(after["ibu_estimate"], 40, "0.01")
    assert [change["metric"] for change in result["changes"]] == ["abv", "ibu"]


def test_fit_moves_only_what_is_outside_the_style(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    assert before["ibu_estimate"] < 60  # Double IPA starts at 60
    fit = {"metric": "fit", "style": "Double IPA"}
    result, after = _move(authenticated_client, body, fit)
    assert 60 < after["ibu_estimate"] < 100
    assert Decimal("1.065") < after["og"] < Decimal("1.085")
    assert result["problems"] == []
    moved = {change["metric"] for change in result["changes"]}
    assert "ibu" in moved

    # Fitting what already fits changes nothing.
    again, _after = _move(authenticated_client, body, fit, fit)
    assert again["changes"] == result["changes"]

    body["ingredients"].pop(1)
    result, _after = _move(authenticated_client, body, {"metric": "fit", "style": "Irish Stout"})
    assert any("SRM" in p and "no color malt" in p for p in result["problems"])
    unknown = _post(authenticated_client, body, {"metric": "fit", "style": "Martian Ale"})
    assert unknown.status_code == 422
