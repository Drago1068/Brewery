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


def _press(client, body, metric, direction):
    response = client.post(f"{API}/adjust", json={**body, "metric": metric, "direction": direction})
    assert response.status_code == 200, response.text
    result = response.json()
    lines = [
        {**line, "amount": amount or line["amount"]}
        for line, amount in zip(body["ingredients"], result["amounts"], strict=True)
    ]
    after = {**body, "ingredients": lines, "apparent_attenuation": result["apparent_attenuation"]}
    return result, _numbers(client, after)


def _near(value, expected, within="0.0002"):
    return abs(value - Decimal(expected)) <= Decimal(within)


@pytest.mark.parametrize("direction,sign", [("up", 1), ("down", -1)])
def test_og_scales_all_grain_and_holds_ibu(authenticated_client, body, direction, sign):
    before = _numbers(authenticated_client, body)
    result, after = _press(authenticated_client, body, "og", direction)
    assert _near(after["og"], round(before["og"], 3) + sign * Decimal("0.002"))
    assert _near(after["ibu_estimate"], before["ibu_estimate"], "0.05")
    malt, crystal, bittering, whirlpool, dry, yeast = result["amounts"]
    assert _near(Decimal(malt) / Decimal(crystal), 20, "0.001")
    assert bittering is not None
    assert whirlpool is dry is yeast is None


def test_abv_moves_by_its_step(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    _result, after = _press(authenticated_client, body, "abv", "up")
    wanted = round(before["abv_percent_estimate"], 1) + Decimal("0.2")
    assert _near(after["abv_percent_estimate"], wanted, "0.002")


def test_ibu_moves_only_the_bittering_hop(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    result, after = _press(authenticated_client, body, "ibu", "up")
    assert _near(after["ibu_estimate"], round(before["ibu_estimate"]) + 2, "0.01")
    assert after["og"] == before["og"]
    assert [amount is not None for amount in result["amounts"]] == [0, 0, 1, 0, 0, 0]

    # With only late hops left, those move; dry hops never do.
    body["ingredients"].pop(2)
    result, _after = _press(authenticated_client, body, "ibu", "down")
    assert [amount is not None for amount in result["amounts"]] == [0, 0, 1, 0, 0]


def test_color_swaps_color_malt_for_base_malt_at_the_same_og(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    result, after = _press(authenticated_client, body, "srm", "up")
    wanted = round(before["color_srm_estimate"], 1) + Decimal("0.5")
    assert _near(after["color_srm_estimate"], wanted, "0.002")
    assert _near(after["og"], before["og"], "0.000001")
    assert Decimal(result["amounts"][0]) < 6000
    assert Decimal(result["amounts"][1]) > 300

    body["ingredients"].pop(1)
    response = authenticated_client.post(
        f"{API}/adjust", json={**body, "metric": "srm", "direction": "up"}
    )
    assert response.status_code == 422
    assert "no color malt" in response.json()["detail"]


def test_fg_moves_the_mash_and_attenuation_not_the_grain(authenticated_client, body):
    before = _numbers(authenticated_client, body)
    result, after = _press(authenticated_client, body, "fg", "down")
    assert _near(after["fg_estimate"], round(before["fg_estimate"], 3) - Decimal("0.001"))
    assert after["og"] == before["og"]
    assert set(result["amounts"]) == {None}
    assert Decimal("64") < Decimal(result["mash_temperature_c"]) < Decimal("66.67")

    for change, words in (
        ({"mash_temperature_c": "64.5"}, "outside 148-158 F"),
        ({"mash_temperature_c": None}, "Set a mash temperature"),
    ):
        response = authenticated_client.post(
            f"{API}/adjust", json={**body, **change, "metric": "fg", "direction": "down"}
        )
        assert response.status_code == 422
        assert words in response.json()["detail"]
