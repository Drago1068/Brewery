"""Recipe version history and best-batch compare."""

import pytest

from tests.test_recipe_actions import _lines, design  # noqa: F401 (fixture)

API = "/api/v1"
LAB = "/api/v1/lab"


def _new_version(client, version_id, lines, note, **extra):
    response = client.post(
        f"{API}/recipe-versions/{version_id}/new-version",
        json={"change_note": note, "ingredients": lines, **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()["version_id"]


def _batch(client, version_id, label, og, fg, rating=None, score=None, match=None):
    batch = client.post(
        f"{LAB}/batches",
        json={"recipe_version_id": version_id, "label": label, "og": og, "fg": fg},
    ).json()
    if rating:
        client.patch(f"{LAB}/batches/{batch['id']}", json={"rating": rating})
    if score is not None or match is not None:
        client.post(
            f"{LAB}/batches/{batch['id']}/tastings",
            json={
                "tasted_on": "2026-12-01",
                "taster": "Brewer",
                "flavor_score": score,
                "off_flavors": ["diacetyl"] if score and score < 10 else [],
                "target_match": match,
            },
        )
    return batch["id"]


@pytest.fixture
def recipe(authenticated_client, design):  # noqa: F811
    client = authenticated_client
    v1 = design["version_id"]
    lines = _lines(design)
    lines[1]["amount"] = "45"  # more bittering hop
    lines[1]["timing_minutes"] = 45
    v2 = _new_version(
        client,
        v1,
        lines,
        "More hop, later",
        mash_steps=[{"name": "Sacch", "temperature_c": "66", "minutes": 60}],
    )
    v3 = _new_version(
        client,
        v2,
        lines[:2] + lines[2:],
        "Mash lower",
        mash_steps=[{"name": "Sacch", "temperature_c": "65", "minutes": 60}],
    )
    batches = {
        "b1": _batch(client, v1, "B1", "1.050", "1.014", rating=2, score=8),
        "b2": _batch(client, v2, "B2", "1.052", "1.011", rating=5, score=18, match=4),
        "b3": _batch(client, v3, "B3", "1.051", "1.010", rating=3),
    }
    return {"recipe_id": design["recipe_id"], "versions": [v1, v2, v3], **batches}


def test_history_lists_versions_with_changes_and_batches(authenticated_client, recipe):
    response = authenticated_client.get(f"{API}/recipes/{recipe['recipe_id']}/history")
    assert response.status_code == 200, response.text
    versions = response.json()["versions"]
    assert [v["version_number"] for v in versions] == [3, 2, 1]
    v3, v2, v1 = versions
    assert v1["changes"] == []
    texts = [c["text"] for c in v2["changes"]]
    assert "Cascade boil: 1.06 oz -> 1.59 oz, 60 -> 45 min" in texts
    assert "Mash step 1 (Sacch): 152 F -> 151 F" in texts
    assert any(t.startswith("Estimated") and "IBU" in t for t in texts)
    assert [c["text"] for c in v3["changes"]] == ["Mash step 1 (Sacch): 151 F -> 149 F"]
    assert v2["change_note"] == "More hop, later"
    assert v2["batches"][0]["label"] == "B2" and v2["batches"][0]["is_best"] is True
    assert v1["batches"][0]["is_best"] is False


def test_compare_picks_the_best_batch_and_shows_recipe_changes(authenticated_client, recipe):
    body = authenticated_client.get(f"{LAB}/batches/{recipe['b3']}/compare").json()
    assert body["other"]["label"] == "B2"
    assert body["other_is_best"] is True and body["this_is_best"] is False
    assert body["other"]["rating"] == 5
    assert body["other"]["target_match"] == 4.0
    assert body["batch"]["attenuation_percent"] == "80.4"
    assert [c["text"] for c in body["recipe_changes"]] == ["Mash step 1 (Sacch): 151 F -> 149 F"]
    assert {c["label"] for c in body["choices"]} == {"B1", "B2"}

    picked = authenticated_client.get(
        f"{LAB}/batches/{recipe['b3']}/compare?with_batch={recipe['b1']}"
    ).json()
    assert picked["other"]["label"] == "B1"
    assert picked["other"]["off_flavors"] == ["diacetyl"]
    assert picked["other_is_best"] is False


def test_compare_on_the_best_batch_says_so(authenticated_client, recipe):
    body = authenticated_client.get(f"{LAB}/batches/{recipe['b2']}/compare").json()
    assert body["this_is_best"] is True
    assert body["other"]["label"] == "B3"  # next best


def test_compare_with_no_other_batches_or_wrong_pick(authenticated_client, design):  # noqa: F811
    only = _batch(authenticated_client, design["version_id"], "Solo", "1.050", "1.012")
    body = authenticated_client.get(f"{LAB}/batches/{only}/compare").json()
    assert body["other"] is None and body["choices"] == [] and body["this_is_best"] is False
    wrong = authenticated_client.get(f"{LAB}/batches/{only}/compare?with_batch={only}")
    assert wrong.status_code == 422
    missing = "00000000-0000-0000-0000-000000000000"
    assert authenticated_client.get(f"{LAB}/batches/{missing}/compare").status_code == 404
    assert authenticated_client.get(f"{API}/recipes/{missing}/history").status_code == 404
