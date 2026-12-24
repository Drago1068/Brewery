"""AI recipe review: context building, storage and the off switch, with a fake model."""

import pytest

from brewing_api.application.ai_review import RecipeReview, Suggestion
from brewing_api.main import app
from brewing_api.presentation.routes.ai_review import get_reviewer

LAB = "/api/v1/lab"


class FakeReviewer:
    model = "fake-reviewer"

    def __init__(self):
        self.contexts = []

    def review(self, context):
        self.contexts.append(context)
        return RecipeReview(
            summary="Clean pale ale; finishes a touch sweet.",
            strengths=["Simple grist"],
            suggestions=[
                Suggestion(
                    area="mash",
                    change="Mash at 150 F instead of 154 F",
                    why="Tasting: 'finish a bit sweet'",
                    confidence="medium",
                )
            ],
            watch_for=["FG under 1.012"],
        )


@pytest.fixture
def reviewer():
    fake = FakeReviewer()
    app.dependency_overrides[get_reviewer] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_reviewer, None)


@pytest.fixture
def version_id(authenticated_client, recipe_payload):
    response = authenticated_client.post("/api/v1/recipes", json=recipe_payload)
    assert response.status_code == 201
    return response.json()["version_id"]


def test_review_is_off_without_a_key(authenticated_client, version_id, monkeypatch):
    from brewing_api.platform.config import get_settings

    monkeypatch.setattr(get_settings(), "gemini_api_key", None)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    response = authenticated_client.post(f"/api/v1/recipe-versions/{version_id}/ai-reviews")
    assert response.status_code == 503
    assert response.json()["code"] == "AI_REVIEW_OFF"


def test_review_sees_target_batches_and_tastings_and_is_stored(
    authenticated_client, version_id, reviewer
):
    authenticated_client.put(
        f"{LAB}/recipe-versions/{version_id}/sensory-target",
        json={"summary": "Dry, crisp", "descriptors": [{"name": "citrus", "intensity": 3}]},
    )
    batch = authenticated_client.post(
        f"{LAB}/batches",
        json={"recipe_version_id": version_id, "label": "B1", "og": "1.056", "fg": "1.016"},
    ).json()
    authenticated_client.post(
        f"{LAB}/batches/{batch['id']}/tastings",
        json={
            "tasted_on": "2026-12-01",
            "taster": "Brewer",
            "flavor_score": 13,
            "off_flavors": ["diacetyl"],
            "comments": {"flavor": "finish a bit sweet"},
            "target_match": 2,
        },
    )

    response = authenticated_client.post(f"/api/v1/recipe-versions/{version_id}/ai-reviews")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["model"] == "fake-reviewer"
    assert body["review"]["suggestions"][0]["area"] == "mash"

    context = reviewer.contexts[0]
    assert context["taste_target"]["summary"] == "Dry, crisp"
    tasting = context["batches"][0]["tastings"][0]
    assert tasting["off_flavors"] == ["diacetyl"]
    assert tasting["target_match_1_to_5"] == 2
    assert context["batches"][0]["measured_og"].startswith("1.056 (")
    assert any(check["check"] == "yeast" for check in context["checks"])
    assert "id" not in context["recipe"]

    listed = authenticated_client.get(f"/api/v1/recipe-versions/{version_id}/ai-reviews").json()
    assert [item["id"] for item in listed] == [body["id"]]


def test_review_of_someone_elses_version_is_not_found(authenticated_client, reviewer):
    missing = "00000000-0000-0000-0000-000000000000"
    response = authenticated_client.post(f"/api/v1/recipe-versions/{missing}/ai-reviews")
    assert response.status_code == 404
    assert reviewer.contexts == []
