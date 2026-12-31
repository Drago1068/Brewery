"""AI recipe review: context building, storage and the off switch, with a fake model."""

import pytest

from brewing_api.application.ai_review import (
    AiReviewer,
    RecipeReview,
    ReviewAnswer,
    Suggestion,
    WhatIfReview,
)
from brewing_api.main import app
from brewing_api.presentation.routes.ai_review import get_reviewer
from tests.test_phase2_core import create_foundation

LAB = "/api/v1/lab"


class FakeReviewer:
    model = "fake-reviewer"

    def __init__(self):
        self.contexts = []
        self.asked = []

    def answer(self, context, review, earlier, question):
        self.asked.append((context, review, earlier, question))
        return ReviewAnswer(answer=f"About: {question}", suggestions=[])

    def review(self, context):
        self.contexts.append(context)
        if "what_if" in context:
            return WhatIfReview(
                summary="Too bitter for a hazy.",
                strengths=[],
                suggestions=[],
                watch_for=[],
                style_change=["Haze is wanted, not a fault"],
            )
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


def _url(version_id):
    return f"/api/v1/recipe-versions/{version_id}/ai-reviews"


def test_what_if_style_judges_against_it_and_leaves_the_recipe_alone(
    authenticated_client, reviewer
):
    equipment, _location, (malt, _hop, _yeast) = create_foundation(authenticated_client)
    line = {"ingredient_id": malt["id"], "amount": "4500", "unit": "g", "use_stage": "MASH"}
    version_id = authenticated_client.post(
        "/api/v1/recipe-designs",
        json={
            "name": "Big Hop",
            "equipment_profile_id": equipment["id"],
            "batch_size_liters": "20",
            "style_name": "Double IPA",
            "ingredients": [line],
        },
    ).json()["version_id"]
    own = authenticated_client.post(_url(version_id)).json()
    assert own["what_if_style"] is None
    assert own["review"]["style_change"] == []

    response = authenticated_client.post(_url(version_id), json={"what_if_style": "Hazy IPA"})
    assert response.status_code == 201, response.text
    assert response.json()["what_if_style"] == "Hazy IPA"
    assert response.json()["review"]["style_change"] == ["Haze is wanted, not a fault"]
    context = reviewer.contexts[1]
    assert context["recipe"]["style"]["name"] == "Hazy IPA"
    assert context["what_if"]["own_style"] == "Double IPA"
    assert context["what_if"]["review_as_own_style"]["summary"] == own["review"]["summary"]

    checks = f"/api/v1/recipe-versions/{version_id}/checks"
    assert authenticated_client.get(checks).json()["style"]["name"] == "Double IPA"
    as_hazy = authenticated_client.get(checks, params={"style": "Hazy IPA"}).json()
    assert as_hazy["style"]["name"] == "Hazy IPA"

    # Its own style is an ordinary review, and an unknown one never reaches the AI.
    same = authenticated_client.post(_url(version_id), json={"what_if_style": "double ipa"}).json()
    assert same["what_if_style"] is None
    unknown = authenticated_client.post(_url(version_id), json={"what_if_style": "Socks"})
    assert unknown.status_code == 422
    assert len(reviewer.contexts) == 3


def test_follow_up_questions_carry_the_conversation(authenticated_client, version_id, reviewer):
    review = authenticated_client.post(_url(version_id), json={"what_if_style": "Hazy IPA"}).json()
    url = f"/api/v1/ai-reviews/{review['id']}/messages"
    first = authenticated_client.post(url, json={"question": " Swap Columbus for Citra? "})
    assert first.status_code == 201, first.text
    authenticated_client.post(url, json={"question": "How much?"})

    context, stored, earlier, question = reviewer.asked[1]
    assert context["recipe"]["style"]["name"] == "Hazy IPA"
    assert stored["summary"] == "Too bitter for a hazy."
    assert [item["question"] for item in earlier] == ["Swap Columbus for Citra?"]
    assert question == "How much?"

    listed = authenticated_client.get(_url(version_id)).json()
    assert [m["question"] for m in listed[0]["messages"]] == [
        "Swap Columbus for Citra?",
        "How much?",
    ]
    assert authenticated_client.post(url, json={"question": "  "}).status_code == 422
    missing = "/api/v1/ai-reviews/00000000-0000-0000-0000-000000000000/messages"
    assert authenticated_client.post(missing, json={"question": "Hi"}).status_code == 404
    assert len(reviewer.asked) == 2

    # Deleting the recipe takes its reviews and their questions along.
    recipe = authenticated_client.get(f"/api/v1/recipe-designs/{version_id}").json()["recipe_id"]
    assert authenticated_client.delete(f"/api/v1/recipes/{recipe}").status_code in (200, 204)


def test_the_model_gets_the_question_last_and_the_right_format():
    class Client:
        model = "m"

        def ask(self, system, prompt, output_format, what):
            self.got = (system, prompt, output_format, what)

    client = Client()
    reviewer = AiReviewer(client)
    reviewer.review({"what_if": {"asked_style": "Hazy IPA"}})
    assert client.got[2] is WhatIfReview
    reviewer.review({})
    assert client.got[2] is RecipeReview
    reviewer.answer({}, {"summary": "Fine"}, [], "Why?")
    assert client.got[1].endswith("The brewer's question:\nWhy?")
    assert client.got[2] is ReviewAnswer
