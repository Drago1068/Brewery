"""AI batch diagnosis: what the model sees, how its draft is pinned to the version,
and how saving the draft as a new version records it. The model is faked."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from brewing_api.application.batch_diagnosis import (
    Diagnosis,
    Finding,
    RecipeChange,
    tilt_summary,
)
from brewing_api.domain.lab.models import LabBatch
from brewing_api.main import app
from brewing_api.platform.database import SessionLocal
from brewing_api.presentation.routes.batch_diagnosis import get_diagnoser
from tests.test_recipe_actions import _lines, design  # noqa: F401 (fixture)

API = "/api/v1"
LAB = "/api/v1/lab"


class FakeDiagnoser:
    model = "fake-diagnoser"

    def __init__(self):
        self.contexts = []

    def diagnose(self, context):
        self.contexts.append(context)
        return Diagnosis(
            summary="Low OG from low efficiency; warm start gave esters.",
            findings=[
                Finding(
                    topic="efficiency",
                    observed="OG 1.044 against 1.050 planned",
                    likely_cause="Lower mash efficiency than the profile",
                    evidence="Planned vs actual: og off",
                    confidence="high",
                )
            ],
            next_version=[
                RecipeChange(
                    kind="ingredient_amount",
                    line=1,
                    value=11,
                    change="Base malt to 11 lb",
                    why="Make up the missing points",
                    confidence="high",
                ),
                RecipeChange(
                    kind="ingredient_amount",
                    line=2,
                    value=40,
                    change="Hop to 40 oz",
                    why="typo",
                    confidence="low",
                ),
                RecipeChange(
                    kind="ingredient_time",
                    line=2,
                    value=45,
                    change="Bittering at 45 min",
                    why="Softer bitterness",
                    confidence="low",
                ),
                RecipeChange(
                    kind="mash_temperature",
                    step=1,
                    value=150,
                    change="Mash at 150 F",
                    why="Finish a bit sweet",
                    confidence="medium",
                ),
                RecipeChange(
                    kind="other",
                    change="Pitch at 64 F",
                    why="Tilt shows 72 F day 0",
                    confidence="medium",
                ),
            ],
            change_note="Base malt 11 lb, mash 150 F",
            measure_next_time=["Pre-boil gravity"],
        )


@pytest.fixture
def diagnoser():
    fake = FakeDiagnoser()
    app.dependency_overrides[get_diagnoser] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_diagnoser, None)


@pytest.fixture
def batch(authenticated_client, design):  # noqa: F811
    version_id = design["version_id"]
    # Give the version a mash step to change.
    response = authenticated_client.post(
        f"{API}/recipe-versions/{version_id}/new-version",
        json={
            "change_note": "Mash step",
            "ingredients": _lines(design),
            "mash_steps": [{"name": "Sacch rest", "temperature_c": "67", "minutes": 60}],
            "fermentation": {
                "profile": "Ale",
                "steps": [{"name": "Primary", "days": "10", "temperature_c": "19"}],
            },
        },
    )
    assert response.status_code == 201, response.text
    version_id = response.json()["version_id"]
    batch = authenticated_client.post(
        f"{LAB}/batches",
        json={"recipe_version_id": version_id, "label": "B7", "og": "1.044", "fg": "1.012"},
    ).json()
    authenticated_client.patch(
        f"{LAB}/batches/{batch['id']}", json={"rating": 3, "review": "Fruity, a bit thin"}
    )
    authenticated_client.post(
        f"{LAB}/batches/{batch['id']}/tastings",
        json={
            "tasted_on": "2026-12-01",
            "taster": "Brewer",
            "flavor_score": 12,
            "comments": {"flavor": "pear esters"},
        },
    )
    link = authenticated_client.post(f"{LAB}/batches/{batch['id']}/tilt-link").json()["path"]
    device = TestClient(app)
    for sg, temp in (("1.044", "72"), ("1.030", "70"), ("1.012", "68")):
        assert device.post(link, data={"SG": sg, "Temp": temp}).status_code == 201
    return batch | {"recipe_version_id": version_id}


def test_diagnosis_is_off_without_a_key(authenticated_client, batch, monkeypatch):
    from brewing_api.platform.config import get_settings

    monkeypatch.setattr(get_settings(), "gemini_api_key", None)
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    response = authenticated_client.post(f"{LAB}/batches/{batch['id']}/diagnoses")
    assert response.status_code == 503
    assert response.json()["code"] == "AI_REVIEW_OFF"


def test_diagnosis_sees_plan_measurements_and_tastings(authenticated_client, batch, diagnoser):
    response = authenticated_client.post(f"{LAB}/batches/{batch['id']}/diagnoses")
    assert response.status_code == 201, response.text
    context = diagnoser.contexts[0]

    assert [line["line"] for line in context["ingredients"]] == [1, 2, 3]
    assert context["ingredients"][0]["unit"] == "lb"
    assert context["ingredients"][1]["unit"] == "oz"
    assert context["mash"]["steps"][0] == {
        "step": 1,
        "name": "Sacch rest",
        "temp_f": 152.6,
        "minutes": 60,
    }
    assert context["fermentation"]["steps"][0]["temp_f"] == 66.2
    og = next(row for row in context["planned_vs_actual"] if row["metric"] == "og")
    assert og["actual"].startswith("1.044 (")
    assert context["batch"]["rating_1_to_5"] == 3
    assert context["batch"]["review"] == "Fruity, a bit thin"
    assert context["tastings"][0]["comments"] == {"flavor": "pear esters"}
    assert context["tilt"]["readings"] == 3
    assert context["tilt"]["temp_f_max"] == 72.0
    assert "id" not in context["batch"]

    listed = authenticated_client.get(f"{LAB}/batches/{batch['id']}/diagnoses").json()
    assert [item["id"] for item in listed] == [response.json()["id"]]


def test_draft_is_pinned_to_lines_and_steps_and_checked(authenticated_client, batch, diagnoser):
    body = authenticated_client.post(f"{LAB}/batches/{batch['id']}/diagnoses").json()
    malt, too_big, timing, mash, other = body["draft"]

    assert malt["applies"] is True
    assert Decimal(malt["amount"]) == (Decimal(11) * Decimal("453.59237")).quantize(
        Decimal("0.0001")
    )
    assert malt["use_stage"] == "MASH"
    assert too_big["applies"] is False and "too large" in too_big["problem"]
    assert timing["applies"] is True and timing["minutes"] == 45
    assert timing["timing_minutes"] == 60  # the line it changes
    assert mash["applies"] is True and mash["step"] == 1
    assert Decimal(mash["temperature_c"]) == Decimal("65.56")
    assert other["applies"] is False
    assert body["diagnosis"]["change_note"] == "Base malt 11 lb, mash 150 F"
    assert body["accepted_version_id"] is None


def test_saving_the_draft_records_the_new_version(authenticated_client, batch, diagnoser, design):  # noqa: F811
    diagnosis = authenticated_client.post(f"{LAB}/batches/{batch['id']}/diagnoses").json()
    source = batch["recipe_version_id"]
    response = authenticated_client.post(
        f"{API}/recipe-versions/{source}/new-version",
        json={
            "change_note": "Base malt 11 lb",
            "ingredients": _lines(design),
            "diagnosis_id": diagnosis["id"],
        },
    )
    assert response.status_code == 201, response.text
    saved = authenticated_client.get(f"{LAB}/diagnoses/{diagnosis['id']}").json()
    assert saved["accepted_version_id"] == response.json()["version_id"]

    # A diagnosis of another version can't be attached to this edit.
    wrong = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "x", "ingredients": _lines(design), "diagnosis_id": diagnosis["id"]},
    )
    assert wrong.status_code == 404


def test_someone_elses_batch_is_not_found(authenticated_client, diagnoser):
    missing = "00000000-0000-0000-0000-000000000000"
    assert authenticated_client.post(f"{LAB}/batches/{missing}/diagnoses").status_code == 404
    assert authenticated_client.get(f"{LAB}/diagnoses/{missing}").status_code == 404
    assert diagnoser.contexts == []


def test_tilt_summary_days_and_settling():
    start = datetime(2026, 12, 1, 18, tzinfo=UTC)
    points = [
        (0, "1.060", "20"),
        (12, "1.050", "21"),
        (30, "1.030", "22"),
        (60, "1.013", "20"),
        (96, "1.012", "19"),
        (140, "1.012", "18"),
    ]
    readings = [
        SimpleNamespace(
            taken_at=start + timedelta(hours=h), gravity=Decimal(g), temperature_c=Decimal(t)
        )
        for h, g, t in points
    ]
    summary = tilt_summary(readings)
    assert summary["readings"] == 6
    assert [day["day"] for day in summary["daily"]] == [0, 1, 2, 4, 5]
    assert summary["daily"][0]["gravity"] == 1.05  # last reading of day 0
    assert summary["days_to_within_2_points_of_final"] == 2.5
    assert summary["temp_f_max"] == 71.6
    assert tilt_summary([]) is None


def test_long_log_keeps_the_first_days_and_the_comments():
    start = datetime(2026, 12, 1, 18, tzinfo=UTC)
    readings = [
        SimpleNamespace(
            taken_at=start + timedelta(days=day),
            gravity=Decimal("1.050") if day == 0 else Decimal("1.010"),
            temperature_c=Decimal("26") if day == 0 else Decimal("2"),
            comment="Dry hops in" if day == 5 else None,
        )
        for day in range(70)
    ]
    summary = tilt_summary(readings)
    assert len(summary["daily"]) == 45
    assert summary["daily"][0]["temp_f_high"] == 78.8  # the warm start
    assert summary["daily"][-1]["day"] == 69
    assert summary["comments"] == [{"day": 5, "comment": "Dry hops in"}]


def test_diagnosis_sees_brew_day_notes_in_both_fermenters(authenticated_client, batch, diagnoser):
    notes = {
        "b": {"at": "2026-12-01T16:00:00Z", "text": "Lid on for the boil"},
        "a": {"at": "2026-12-01T12:00:00Z", "text": "Used the garden hose"},
    }
    response = authenticated_client.patch(
        f"{LAB}/batches/{batch['id']}/brew-day", json={"notes": notes}
    )
    assert response.status_code == 200, response.text
    written = ["Used the garden hose", "Lid on for the boil"]
    authenticated_client.post(f"{LAB}/batches/{batch['id']}/diagnoses")
    assert diagnoser.contexts[-1]["batch"]["brew_day_notes"] == written

    with SessionLocal() as db:
        first = db.get(LabBatch, uuid.UUID(batch["id"]))
        twin = LabBatch(
            owner_id=first.owner_id,
            recipe_version_id=first.recipe_version_id,
            label="B7 second fermenter",
            brewed_with_id=first.id,
            wort_share=Decimal("0.5"),
        )
        db.add(twin)
        db.commit()
        twin_id = twin.id
    authenticated_client.post(f"{LAB}/batches/{twin_id}/diagnoses")
    assert diagnoser.contexts[-1]["batch"]["brew_day_notes"] == written
