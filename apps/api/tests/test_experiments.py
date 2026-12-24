"""Planned experiments: one change, two batches, a blind comparison and a decision."""

import uuid
from decimal import Decimal

import pytest

from brewing_api.application.experiments import fair_checks, verdict
from brewing_api.application.qa_panels import triangle_odds
from tests.test_recipe_actions import design  # noqa: F401 (fixture)
from tests.test_stock import _on_hand

API = "/api/v1"
LAB = f"{API}/lab"


def _get(client, path):
    response = client.get(f"{API}{path}")
    assert response.status_code == 200, response.text
    return response.json()


def _lines(body):
    keys = ("ingredient_id", "use_stage", "timing_minutes", "amount")
    return [{k: line[k] for k in keys} for line in body["ingredients"]]


@pytest.fixture
def recipe(authenticated_client, design):  # noqa: F811
    """House Pale with a dry hop, a mash step and a fermentation schedule."""
    client = authenticated_client
    lines = _lines(design) if "use_stage" in design["ingredients"][0] else []
    units = {line["ingredient_id"]: line["unit"] for line in design["ingredients"]}
    hop = next(line for line in lines if line["use_stage"] == "BOIL")
    lines.append({**hop, "use_stage": "DRY_HOP", "timing_minutes": None, "amount": "100"})
    response = client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={
            "change_note": "Dry hop",
            "ingredients": [{**line, "unit": units[line["ingredient_id"]]} for line in lines],
            "mash_steps": [{"name": "Sacch", "temperature_c": "67", "minutes": 60}],
            "target_mash_ph": "5.35",
            "fermentation": {"steps": [{"name": "Primary", "days": 10, "temperature_c": "19"}]},
        },
    )
    assert response.status_code == 201, response.text
    return _get(client, f"/recipe-designs/{response.json()['version_id']}")


def _line(recipe, stage):
    return next(line for line in _lines(recipe) if line["use_stage"] == stage)


def _create(client, recipe, change, design="separate", status=201, **extra):  # noqa: F811
    response = client.post(
        f"{LAB}/experiments",
        json={
            "control_version_id": recipe["version_id"],
            "change": change,
            "design": design,
            **extra,
        },
    )
    assert response.status_code == status, response.text
    return response.json()


def _more_dry_hop(recipe):
    line = _line(recipe, "DRY_HOP")
    return {"kind": "ingredient_amount", "line": line, "amount": "200"}


def _patch_batch(client, batch, **body):
    response = client.patch(f"{LAB}/batches/{batch['id']}", json=body)
    assert response.status_code == 200, response.text


def test_only_the_named_change_differs(authenticated_client, recipe):
    client = authenticated_client
    made = _create(client, recipe, _more_dry_hop(recipe), expectation="More aroma")
    assert made["change"]["text"] == "Cascade dry hop 3.53 oz to 7.05 oz"
    assert made["title"] == "House Pale: Cascade dry hop 3.53 oz to 7.05 oz"
    assert made["status"] == "planned" and made["expectation"] == "More aroma"
    assert [c["text"] for c in made["recipe_changes"]] == ["Cascade dry hop: 3.53 oz -> 7.05 oz"]
    assert (made["control"]["version_number"], made["variant"]["version_number"]) == (2, 3)
    changed = _get(client, f"/recipe-designs/{made['variant']['version_id']}")
    assert changed["change_note"].startswith("Experiment: ")
    assert len(changed["ingredients"]) == len(recipe["ingredients"])
    assert changed["calculations"]["og"] == recipe["calculations"]["og"]
    labels = {b["label"] for b in _get(client, "/lab/batches")}
    assert labels == {f"{made['title']} · A as is", f"{made['title']} · B changed"}


def test_each_kind_of_change(authenticated_client, recipe):
    client = authenticated_client
    boil, yeast = _line(recipe, "BOIL"), _line(recipe, "FERMENTATION")

    def text(change):
        return _create(client, recipe, change)["change"]["text"]

    assert (
        text({"kind": "ingredient_time", "line": boil, "minutes": 30})
        == "Cascade boil 60 min to 30 min"
    )
    assert (
        text({"kind": "remove_ingredient", "line": _line(recipe, "DRY_HOP")})
        == "Without Cascade dry hop (3.53 oz)"
    )
    mash = _create(client, recipe, {"kind": "mash_temperature", "step": 1, "temperature_c": "64"})
    assert mash["change"]["text"] == "Mash 153 to 147°F"
    assert [c["text"] for c in mash["recipe_changes"]] == ["Mash step 1 (Sacch): 153 F -> 147 F"]
    ferment = {"kind": "fermentation_temperature", "step": 1, "temperature_c": "22"}
    assert text(ferment) == "Ferment 66 to 72°F"
    assert text({"kind": "mash_ph", "ph": "5.2"}) == "Mash pH 5.35 to 5.20"

    other = client.post(
        f"{API}/ingredients",
        json={
            "name": "London Ale III",
            "category": "YEAST",
            "canonical_unit": "each",
            "attributes": {"min_attenuation_percent": "70", "max_attenuation_percent": "74"},
        },
    ).json()
    swap = _create(
        client,
        recipe,
        {"kind": "swap_ingredient", "line": yeast, "ingredient_id": other["id"]},
        design="split",
    )
    assert swap["change"]["text"].startswith("London Ale III instead of US-05")
    changed = _get(client, f"/recipe-designs/{swap['variant']['version_id']}")
    assert Decimal(changed["calculations"]["apparent_attenuation_assumption"]) == Decimal("0.72")
    assert next(c for c in swap["checks"] if c["key"] == "changes")["status"] == "ok"


def test_changes_that_make_no_sense_are_refused_and_leave_nothing(authenticated_client, recipe):
    client = authenticated_client
    boil = _line(recipe, "BOIL")
    malt = _line(recipe, "MASH")
    before = len(_get(client, f"/recipes/{recipe['recipe_id']}/versions"))
    for change, status in (
        ({"kind": "ingredient_amount", "line": boil, "amount": boil["amount"]}, 400),
        ({"kind": "ingredient_amount", "line": {**boil, "amount": "1"}, "amount": "9"}, 400),
        ({"kind": "swap_ingredient", "line": boil, "ingredient_id": malt["ingredient_id"]}, 400),
        ({"kind": "mash_temperature", "step": 4, "temperature_c": "64"}, 400),
        ({"kind": "mash_ph", "ph": "5.35"}, 400),
        ({"kind": "version", "version_id": recipe["version_id"]}, 400),
        ({"kind": "version", "version_id": str(uuid.uuid4())}, 404),
        ({"kind": "teleport"}, 422),
    ):
        _create(client, recipe, change, status=status)
    # A hop in the boil decides the wort, so one brew day can't serve both beers.
    wort = {"kind": "ingredient_amount", "line": boil, "amount": "60"}
    refused = _create(client, recipe, wort, design="split", status=400)
    assert "Brew two batches" in refused["detail"]
    assert len(_get(client, f"/recipes/{recipe['recipe_id']}/versions")) == before
    assert _get(client, "/lab/batches") == [] and _get(client, "/lab/experiments") == []


def test_split_brew_shares_the_brew_day_and_the_stock(authenticated_client, recipe):
    client = authenticated_client
    made = _create(client, recipe, _more_dry_hop(recipe), design="split")
    a, b = made["control"]["batch"], made["variant"]["batch"]
    assert made["fermenter_plan"]["control"][0].startswith("0.50 each US-05") or any(
        "Cascade (dry hop)" in line for line in made["fermenter_plan"]["control"]
    )
    assert any("3.53 oz Cascade" in line for line in made["fermenter_plan"]["variant"])

    day = client.patch(
        f"{LAB}/batches/{a['id']}/brew-day",
        json={
            "done": {"mash-in": "2026-12-24T15:00:00Z", "pitch": "2026-12-24T21:00:00Z"},
            "entries": {"og": "1.052", "mash_ph": "5.36", "fermenter_volume_liters": "10"},
            "today": "2026-12-24",
        },
    ).json()
    assert day["split"] == {
        "second": False,
        "other_batch_id": b["id"],
        "other_label": f"{made['title']} · B changed",
    }
    assert Decimal(day["planned"]["fermenter_volume_liters"]) == 10
    volume = next(r for r in day["planned_vs_actual"]["rows"] if r["metric"] == "volume_liters")
    assert volume["status"] == "ok"
    twin = _get(client, f"/lab/batches/{b['id']}/brew-day")
    assert twin["split"]["second"] is True
    assert set(twin["progress"]["done"]) == {"mash-in"}, "its own yeast is still to pitch"
    assert twin["progress"]["entries"]["og"] == "1.0520"
    assert twin["progress"]["entries"]["mash_ph"] == "5.36"
    assert "fermenter_volume_liters" not in twin["progress"]["entries"]
    client.patch(
        f"{LAB}/batches/{b['id']}/brew-day", json={"done": {"pitch": "2026-12-24T21:05:00Z"}}
    )
    _patch_batch(client, a, og="1.054")
    twin = _get(client, f"/lab/batches/{b['id']}/brew-day")
    assert twin["progress"]["entries"]["og"] == "1.0540" and "pitch" in twin["progress"]["done"]
    later = next(s for s in twin["steps"] if s["key"] == "later")
    assert Decimal(later["items"][0]["amount"]) == 100, "half of the 200 g dry hop"

    malt, hop = _line(recipe, "MASH")["ingredient_id"], _line(recipe, "DRY_HOP")["ingredient_id"]
    for ingredient in (malt, hop):
        client.post(f"{API}/stock/{ingredient}", json={"mode": "add", "amount": "5000"})
    for batch in (a, b):
        assert client.post(f"{LAB}/batches/{batch['id']}/stock/take").status_code == 200
    assert _on_hand(client, malt) == 500, "grain for one brew day, not two"
    assert _on_hand(client, hop) == 5000 - 30 - 50 - 100
    checks = {c["key"] for c in _get(client, f"/lab/experiments/{made['id']}")["checks"]}
    assert "og" not in checks and "pitch_temperature_c" in checks


def _taste(client, made, right, wrong=0, liked="odd"):
    """A triangle panel started from the changed beer (sample A is the variant)."""
    a, b = made["control"]["batch"]["id"], made["variant"]["batch"]["id"]
    panel = client.post(
        f"{LAB}/batches/{b}/qa-panels",
        json={"kind": "triangle", "seats": right + wrong, "compare_batch_id": a},
    ).json()
    for index, seat in enumerate(panel["setup"]["seats"]):
        odd = next(c for c in seat["cups"] if c["code"] == seat["odd_code"])
        pick = odd if index < right else next(c for c in seat["cups"] if c is not odd)
        # Everyone who is right likes the changed beer, whichever cup it was in.
        preference = "none" if liked == "none" else "odd" if odd["sample"] == "A" else "pair"
        response = client.post(
            f"{LAB}/qa-panels/{panel['id']}/responses",
            json={
                "taster": f"T{index}",
                "seat": seat["seat"],
                "picked_code": pick["code"],
                "preference": preference,
            },
        )
        assert response.status_code == 201, response.text
    return response.json()


def test_from_plan_to_decision(authenticated_client, recipe):
    client = authenticated_client
    made = _create(client, recipe, _more_dry_hop(recipe))
    url = f"/lab/experiments/{made['id']}"
    for arm, og in (("control", "1.050"), ("variant", "1.056")):
        batch = made[arm]["batch"]
        _patch_batch(client, batch, og=og, fg="1.011", packaged_on="2026-12-20")
    ready = _get(client, url)
    assert ready["status"] == "tasting"
    assert ready["verdict"]["headline"] == "Not tasted blind yet"
    assert next(c for c in ready["checks"] if c["key"] == "og")["status"] == "warn"

    panel = _taste(client, made, right=7, wrong=2)
    assert panel["summary"]["preferred"] == {"A": 7, "B": 0, "none": 0}
    result = _get(client, url)
    assert result["blind"]["result"] == "different"
    assert (result["blind"]["variant"], result["blind"]["control"]) == (7, 0)
    assert result["verdict"]["suggestion"] == "use_change"
    assert "differed in more than the change" in result["verdict"]["caveats"][0]
    assert [p["id"] for p in result["panels"]] == [panel["id"]]
    listed = _get(client, f"/lab/experiments?batch_id={made['variant']['batch']['id']}")
    assert [e["id"] for e in listed] == [made["id"]]
    assert result["current"] == "variant"

    kept = client.patch(
        f"{API}{url}",
        json={"decision": "keep_original", "conclusion": "Too green", "make_current": True},
    ).json()
    assert (kept["status"], kept["conclusion"], kept["current"]) == (
        "decided",
        "Too green",
        "control",
    )
    versions = _get(client, f"/recipes/{recipe['recipe_id']}/versions")
    assert versions[0]["version_number"] == 4 and "Same as v2" in versions[0]["change_note"]
    restored = _get(client, f"/recipe-designs/{versions[0]['version_id']}")
    assert sorted(map(str, _lines(restored))) == sorted(map(str, _lines(recipe)))
    client.patch(f"{API}{url}", json={"decision": "keep_original", "make_current": True})
    assert len(_get(client, f"/recipes/{recipe['recipe_id']}/versions")) == 4, "not copied twice"
    reopened = client.patch(f"{API}{url}", json={"decision": None}).json()
    assert reopened["status"] == "tasting" and reopened["decided_on"] is None


def test_against_a_batch_already_brewed_and_another_round(authenticated_client, recipe):
    client = authenticated_client
    old = client.post(
        f"{LAB}/batches", json={"recipe_version_id": recipe["version_id"], "label": "Old one"}
    ).json()
    change = _more_dry_hop(recipe)
    _create(client, recipe, change, design="split", control_batch_id=old["id"], status=400)
    made = _create(client, recipe, change, control_batch_id=old["id"])
    assert made["control"]["batch"]["label"] == "Old one"
    again = _create(
        client, recipe, {"kind": "version", "version_id": made["variant"]["version_id"]}
    )
    assert again["change"]["text"] == "v2 against v3"
    assert next(c for c in again["checks"] if c["key"] == "changes")["count"] == 1

    # The version is still in use by the second round, so deleting the first keeps it.
    assert client.delete(f"{LAB}/experiments/{made['id']}").status_code == 204
    versions = _get(client, f"/recipes/{recipe['recipe_id']}/versions")
    assert versions[0]["version_id"] == made["variant"]["version_id"]
    assert client.delete(f"{API}/recipe-versions/{versions[0]['version_id']}").status_code == 409
    labels = {b["label"] for b in _get(client, "/lab/batches")}
    assert "Old one" in labels and len(labels) == 3


def test_deleting_a_plan_removes_what_was_never_brewed(authenticated_client, recipe):
    client = authenticated_client
    made = _create(client, recipe, _more_dry_hop(recipe))
    _patch_batch(client, made["control"]["batch"], brew_date="2026-12-24")
    assert client.delete(f"{LAB}/experiments/{made['id']}").status_code == 204
    left = _get(client, "/lab/batches")
    assert [b["id"] for b in left] == [made["control"]["batch"]["id"]]
    versions = _get(client, f"/recipes/{recipe['recipe_id']}/versions")
    assert [v["version_number"] for v in versions] == [2, 1]


def test_a_cancelled_batch_can_be_set_up_again(authenticated_client, recipe):
    client = authenticated_client
    made = _create(client, recipe, _more_dry_hop(recipe), design="split")
    url = f"{LAB}/experiments/{made['id']}/batches"
    assert client.post(url, json={"arm": "control"}).status_code == 409
    client.delete(f"{LAB}/batches/{made['control']['batch']['id']}")
    gone = _get(client, f"/lab/experiments/{made['id']}")
    assert gone["control"]["batch"] is None and gone["results"] is None and gone["verdict"] is None
    fresh = client.post(url, json={"arm": "control"}).json()
    twin = _get(client, f"/lab/batches/{made['variant']['batch']['id']}/brew-day")
    assert twin["split"]["second"] is True
    assert twin["split"]["other_batch_id"] == fresh["control"]["batch"]["id"]


def test_fair_test_expects_the_planned_difference():
    same = {"og": Decimal("1.050"), "mash_ph": None, "pitch_temperature_c": None}
    plan = {**same, "mash_temperature_c": Decimal("67"), "max_temperature_c": None}
    lower = {**plan, "mash_temperature_c": Decimal("64")}

    def status(a, b, key):
        checks = fair_checks({"og": "1.050", **a}, {"og": "1.051", **b}, (plan, lower), 1, False)
        return next(c["status"] for c in checks if c["key"] == key)

    assert status({"mash_temperature_c": "67"}, {"mash_temperature_c": "64.2"}, "og") == "ok"
    key = "mash_temperature_c"
    assert status({key: "67"}, {key: "64.2"}, key) == "ok"
    assert status({key: "67"}, {key: "66.8"}, key) == "warn", "the change was never made"
    assert status({key: "67"}, {}, key) == "missing"


def test_verdict_says_when_a_test_was_too_small():
    # Published power for a triangle test at 50% discriminators, alpha 0.05.
    assert triangle_odds(12) == {"tasters": 12, "needed": 8, "chance_percent": 63}
    assert triangle_odds(0)["needed"] is None

    def read(n, right, control=0, variant=0, scores=(None, None)):
        odds = triangle_odds(n)
        blind = {
            "tasters": n,
            "correct": right,
            "control": control,
            "variant": variant,
            "none": 0,
            "needed": odds["needed"],
            "chance_percent": odds["chance_percent"],
            "result": "different" if right >= odds["needed"] else "same",
        }
        a, b = ({"average_score": score} for score in scores)
        return verdict(blind, a, b, [], True)

    assert read(5, 2)["headline"] == "Not settled" and read(5, 2)["suggestion"] == "repeat"
    assert read(24, 8)["suggestion"] == "keep_original"
    assert read(12, 9, control=6, variant=1)["headline"].endswith("the original is better")
    split_vote = read(12, 9, control=4, variant=4)
    assert split_vote["suggestion"] is None and "Favorites were split" in split_vote["text"]
    assert read(12, 9, scores=(34, 40.5))["suggestion"] == "use_change"
