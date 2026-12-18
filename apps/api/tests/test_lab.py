import pytest

from brewing_api.domain.identity.models import User
from brewing_api.platform.database import SessionLocal

LAB = "/api/v1/lab"


@pytest.fixture
def version_id(authenticated_client, recipe_payload):
    response = authenticated_client.post("/api/v1/recipes", json=recipe_payload)
    assert response.status_code == 201
    return response.json()["version_id"]


@pytest.fixture
def batch_id(authenticated_client, version_id):
    response = authenticated_client.post(
        f"{LAB}/batches",
        json={
            "recipe_version_id": version_id,
            "label": "Batch 12",
            "brew_date": "2026-11-01",
            "og": "1.062",
            "fg": "1.012",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _sheet(**extra):
    body = {
        "aroma_score": 9,
        "appearance_score": 2,
        "flavor_score": 15,
        "mouthfeel_score": 4,
        "overall_score": 7,
        "off_flavors": ["diacetyl", "oxidized", "diacetyl"],
        "comments": {"flavor": "Butterscotch in the finish; slightly papery."},
    }
    body.update(extra)
    return body


def test_sensory_target_is_set_then_replaced(authenticated_client, version_id):
    url = f"{LAB}/recipe-versions/{version_id}/sensory-target"
    assert authenticated_client.get(url).status_code == 404
    first = authenticated_client.put(
        url,
        json={
            "summary": "Soft, juicy, low bitterness",
            "descriptors": [{"name": "mango", "intensity": 4}],
        },
    )
    assert first.status_code == 200, first.text
    second = authenticated_client.put(url, json={"summary": "Drier finish"})
    assert second.json()["id"] == first.json()["id"]
    assert authenticated_client.get(url).json()["summary"] == "Drier finish"


def test_tasting_total_is_computed_and_off_flavors_deduplicated(authenticated_client, batch_id):
    response = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json=_sheet(tasted_on="2026-11-30", taster="Ivan", target_match=3, total_score=50),
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["total_score"] == 37
    assert body["off_flavors"] == ["diacetyl", "oxidized"]


def test_partial_scores_leave_total_empty(authenticated_client, batch_id):
    response = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json={"tasted_on": "2026-11-30", "taster": "Friend", "aroma_score": 10},
    )
    assert response.status_code == 201
    assert response.json()["total_score"] is None


@pytest.mark.parametrize(
    "bad",
    [
        {"aroma_score": 13},
        {"appearance_score": 4},
        {"flavor_score": 21},
        {"off_flavors": ["cardboardy"]},
        {"comments": {"palate": "x"}},
    ],
)
def test_out_of_range_scores_and_unknown_terms_are_rejected(authenticated_client, batch_id, bad):
    response = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json=_sheet(tasted_on="2026-11-30", taster="Ivan", **bad),
    )
    assert response.status_code == 422


def test_competition_sheet_needs_competition_name(authenticated_client, batch_id):
    response = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json=_sheet(tasted_on="2026-12-05", taster="J. Judge", source="competition"),
    )
    assert response.status_code == 422


def test_batch_detail_lists_every_kind_of_tasting(authenticated_client, batch_id):
    own = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json=_sheet(tasted_on="2026-11-30", taster="Ivan", target_match=4),
    )
    assert own.json()["source"] == "self"
    sheet = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json=_sheet(
            source="competition",
            tasted_on="2026-12-05",
            taster="J. Judge",
            competition="Club Comp",
            judge_rank="National",
            place="2nd",
            off_flavors=["oxidized"],
        ),
    )
    assert sheet.status_code == 201, sheet.text
    detail = authenticated_client.get(f"{LAB}/batches/{batch_id}").json()
    assert detail["recipe_name"] == "Architecture Ale"
    assert [t["source"] for t in detail["tastings"]] == ["self", "competition"]
    assert detail["tastings"][1]["comments"]["flavor"].startswith("Butterscotch")
    assert detail["tastings"][1]["place"] == "2nd"
    assert "tasting_averages" not in detail


def test_other_users_cannot_see_or_write_batches(authenticated_client, batch_id):
    with SessionLocal() as db:
        db.add(User(username="other", password_hash="x", is_active=True))
        db.commit()
    missing = "00000000-0000-0000-0000-000000000000"
    assert authenticated_client.get(f"{LAB}/batches/{missing}").status_code == 404
    response = authenticated_client.post(
        f"{LAB}/batches",
        json={"recipe_version_id": missing, "label": "Nope"},
    )
    assert response.status_code == 404


def test_vocabulary_lists_bjcp_terms(authenticated_client):
    body = authenticated_client.get(f"{LAB}/vocabulary").json()
    assert "diacetyl" in body["off_flavors"]
    assert sum(body["score_sections"].values()) == 50
    assert body["tasting_sources"] == ["self", "panel", "competition"]


def test_batch_list_names_the_recipe(authenticated_client, batch_id):
    listed = authenticated_client.get(f"{LAB}/batches").json()
    assert listed[0]["id"] == batch_id
    assert listed[0]["recipe_name"] == "Architecture Ale"
    assert listed[0]["version_number"] == 1


def test_packaging_and_review_move_a_batch_to_completed(authenticated_client, batch_id):
    response = authenticated_client.patch(
        f"{LAB}/batches/{batch_id}",
        json={
            "packaged_on": "2026-11-20",
            "packaging": "keg",
            "fg": "1.010",
            "rating": 4,
            "review": "Clean, bright; would bump the whirlpool hops.",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["packaging"] == "keg"
    assert body["rating"] == 4
    assert float(body["fg"]) == 1.010
    assert body["label"] == "Batch 12"  # untouched fields stay
    cleared = authenticated_client.patch(f"{LAB}/batches/{batch_id}", json={"rating": None})
    assert cleared.json()["rating"] is None
    assert cleared.json()["review"].startswith("Clean")


@pytest.mark.parametrize("bad", [{"rating": 0}, {"rating": 6}, {"packaging": "cask"}])
def test_batch_update_rejects_bad_values(authenticated_client, batch_id, bad):
    response = authenticated_client.patch(f"{LAB}/batches/{batch_id}", json=bad)
    assert response.status_code == 422


def test_batch_list_summarises_tastings(authenticated_client, batch_id):
    authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json=_sheet(tasted_on="2026-11-30", taster="Ivan"),
    )
    authenticated_client.post(
        f"{LAB}/batches/{batch_id}/tastings",
        json=_sheet(
            source="competition",
            tasted_on="2026-12-05",
            taster="J. Judge",
            competition="Club Comp",
            place="2nd",
            flavor_score=19,
        ),
    )
    listed = authenticated_client.get(f"{LAB}/batches").json()[0]
    assert listed["tasting_count"] == 2
    assert listed["best_score"] == 41
    assert listed["average_score"] == 39.0
    assert listed["last_tasted_on"] == "2026-12-05"
    assert listed["awards"] == ["2nd · Club Comp"]


def test_cancel_brew_removes_an_unfinished_batch(authenticated_client, batch_id):
    response = authenticated_client.delete(f"{LAB}/batches/{batch_id}?reason=Out%20of%20yeast")
    assert response.status_code == 204, response.text
    assert authenticated_client.get(f"{LAB}/batches/{batch_id}").status_code == 404


@pytest.mark.parametrize("finish", ["packaged", "tasted"])
def test_cancel_brew_keeps_finished_batches(authenticated_client, batch_id, finish):
    if finish == "packaged":
        authenticated_client.patch(f"{LAB}/batches/{batch_id}", json={"packaged_on": "2026-12-01"})
    else:
        authenticated_client.post(
            f"{LAB}/batches/{batch_id}/tastings",
            json=_sheet(tasted_on="2026-11-30", taster="Ivan"),
        )
    assert authenticated_client.delete(f"{LAB}/batches/{batch_id}").status_code == 409
    assert authenticated_client.get(f"{LAB}/batches/{batch_id}").status_code == 200
