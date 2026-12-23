"""Fermentation menu: forecast, stall warning, fermenter log, Tilt file import."""

import random
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from math import exp, log

import pytest

from brewing_api.application.fermentation_forecast import Expected, forecast
from brewing_api.platform.time import frozen_clock

LAB = "/api/v1/lab"
ALE = Expected(og=60, fg=14, fg_sd=4, hours=168, hours_sd=100)
LAGER = Expected(og=50, fg=11, fg_sd=4, hours=336, hours_sd=200)


def beer(og, fg, rate, middle):
    """A made-up fermentation: gravity by hour, and the hour it is within a point of FG."""
    top = 1 + exp(-rate * middle)
    return (
        lambda t: fg + (og - fg) * top / (1 + exp(min(rate * (t - middle), 60))),
        middle + log((og - fg) * top - 1) / rate,
    )


def tilt(curve, hours, noise=0.8):
    rng = random.Random(1)
    return [(t / 4, curve(t / 4) + rng.gauss(0, noise)) for t in range(int(hours * 4) + 1)]


@pytest.mark.parametrize(
    ("shape", "expected", "after"),
    [
        ((60, 12, 0.08, 36), ALE, 36),
        ((60, 18, 0.08, 40), ALE, 48),
        ((50, 10, 0.025, 110), LAGER, 144),
        ((70, 14, 0.2, 14), ALE, 24),
    ],
    ids=["ale", "finishes high", "lager", "kveik"],
)
def test_forecast_finds_the_finish_from_a_noisy_tilt(shape, expected, after):
    curve, finish = beer(*shape)
    result = forecast(tilt(curve, after), expected)
    assert result.status == "fermenting"
    assert result.early_hours <= finish <= result.late_hours
    assert abs(result.finish_hours - finish) < 24


def test_forecast_works_from_one_hand_reading_a_day():
    curve, finish = beer(60, 12, 0.08, 36)
    result = forecast([(t, curve(t)) for t in (0, 24, 48, 72)], ALE)
    assert abs(result.finish_hours - finish) < 24
    assert abs(result.fg - 12) < 2


def test_no_forecast_until_gravity_moves_and_a_late_start_warns():
    assert forecast([], ALE).status == "waiting"
    early = forecast([(0, 60), (12, 60)], ALE)
    assert (early.status, early.warnings, early.finish_hours) == ("waiting", [], None)
    assert forecast([(0, 60), (40, 59.5)], ALE).warnings == ["slow_start"]
    # A cold lager pitch gets longer before it is called slow.
    cold = [(0, 10.0), (40, 10.0)]
    assert forecast([(0, 60), (40, 59.5)], ALE, cold).warnings == []


def test_stall_is_flat_and_well_above_final_gravity():
    curve, _ = beer(60, 26, 0.12, 30)
    stuck = tilt(curve, 150)
    result = forecast(stuck, ALE, [(0, 20.0), (100, 20.0), (150, 16.0)])
    assert result.status == "stalled"
    assert result.warnings == ["stalled", "temperature_fell"]
    assert result.finish_hours is None
    # The same flat line at the expected gravity is a finished beer.
    curve, _ = beer(60, 14, 0.12, 30)
    assert forecast(tilt(curve, 150), ALE).status == "stable"


@pytest.fixture
def batch(authenticated_client, recipe_payload):
    version = authenticated_client.post("/api/v1/recipes", json=recipe_payload).json()["version_id"]
    response = authenticated_client.post(
        f"{LAB}/batches",
        json={"recipe_version_id": version, "label": "Batch 12", "og": "1.060"},
    )
    assert response.status_code == 201
    return response.json()


def test_batch_moves_through_the_fermentation_menu(authenticated_client, batch):
    client, url = authenticated_client, f"{LAB}/batches/{batch['id']}"
    menu = client.get(f"{LAB}/fermentations").json()
    assert menu["batches"] == []
    assert [b["label"] for b in menu["waiting"]] == ["Batch 12"]

    now = datetime.now(UTC)
    pitched = now - timedelta(days=3)
    started = client.post(
        f"{url}/fermentation/start", json={"fermenter": " 3 ", "pitched_at": pitched.isoformat()}
    )
    assert started.status_code == 200, started.text
    assert started.json()["fermenter"] == "3"
    # The same tick the brew-day screen uses.
    assert "pitch" in client.get(f"{url}/brew-day").json()["progress"]["done"]

    for days, gravity in ((0, "1.060"), (1, "1.046"), (2, "1.026"), (3, "1.018")):
        body = {"gravity": gravity, "taken_at": (pitched + timedelta(days=days)).isoformat()}
        saved = client.post(f"{url}/readings", json=body)
        assert saved.status_code == 201, saved.text
        assert saved.json()["fermenter"] == "3"

    menu = client.get(f"{LAB}/fermentations").json()
    assert menu["waiting"] == []
    (row,) = menu["batches"]
    assert (row["stage"], row["status"], row["fermenter"]) == ("fermenting", "fermenting", "3")
    assert row["finish_early"] <= row["finish_at"] <= row["finish_late"]
    detail = client.get(f"{url}/fermentation").json()
    assert len(detail["readings"]) == 4 and len(detail["curve"]) > 10
    listed = client.get(f"{LAB}/batches").json()
    assert listed[0]["stage"] == "fermenting"

    assert client.patch(url, json={"fg": "1.012"}).json()["fg"] is not None
    (row,) = client.get(f"{LAB}/fermentations").json()["batches"]
    assert (row["stage"], row["status"], row["finish_at"]) == ("finished", "finished", None)
    client.patch(url, json={"packaged_on": now.date().isoformat()})
    assert client.get(f"{LAB}/fermentations").json()["batches"] == []


def test_a_first_reading_days_after_brewing_counts_as_fermenting(authenticated_client, batch):
    client, url = authenticated_client, f"{LAB}/batches/{batch['id']}"
    brewed = datetime.now(UTC) - timedelta(days=3)
    client.patch(url, json={"brew_date": brewed.date().isoformat()})
    client.post(f"{url}/readings", json={"gravity": "1.040"})
    detail = client.get(f"{url}/fermentation").json()
    assert (detail["status"], detail["warnings"]) == ("fermenting", [])


def test_fermenter_is_kept_on_each_reading(authenticated_client, batch):
    client, url = authenticated_client, f"{LAB}/batches/{batch['id']}"
    client.post(f"{url}/readings", json={"gravity": "1.050"})
    client.patch(url, json={"fermenter": "FV1"})  # first name covers earlier readings
    client.patch(url, json={"fermenter": "FV2"})  # a transfer does not
    client.post(f"{url}/readings", json={"gravity": "1.020"})
    assert [r["fermenter"] for r in client.get(f"{url}/readings").json()] == ["FV1", "FV2"]


def test_hand_reading_time_cannot_be_in_the_future(authenticated_client, batch):
    later = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    response = authenticated_client.post(
        f"{LAB}/batches/{batch['id']}/readings", json={"gravity": "1.050", "taken_at": later}
    )
    assert response.status_code == 422


def test_tilt_file_import_skips_what_is_already_there(authenticated_client, batch):
    client, url = authenticated_client, f"{LAB}/batches/{batch['id']}"
    start = datetime.now(UTC) - timedelta(days=2)
    rows = [
        {
            "taken_at": (start + timedelta(minutes=15 * i)).isoformat(),
            "gravity": "1.050",
            "temperature_c": "20.00",
            "device": "Tilt RED",
        }
        for i in range(20)
    ]
    first = client.post(f"{url}/readings/import", json={"readings": rows[:12]})
    assert first.json() == {"added": 12, "skipped": 0}
    again = client.post(f"{url}/readings/import", json={"readings": rows})
    assert again.json() == {"added": 8, "skipped": 12}

    client.post(f"{url}/readings", json={"gravity": "1.049"})
    assert client.delete(f"{url}/readings/import").status_code == 204
    assert [r["source"] for r in client.get(f"{url}/readings").json()] == ["manual"]


def test_tilt_is_shifted_to_match_the_meter(authenticated_client, batch):
    client, url = authenticated_client, f"{LAB}/batches/{batch['id']}"
    start = datetime.now(UTC) - timedelta(days=2)
    rows = [
        {"taken_at": (start + timedelta(hours=i)).isoformat(), "gravity": str(1.055 - i / 2000)}
        for i in range(49)
    ]
    client.post(f"{url}/readings/import", json={"readings": rows})
    assert client.get(f"{url}/fermentation").json()["tilt_offset_points"] == 0
    client.post(f"{url}/readings", json={"gravity": "1.028"})
    detail = client.get(f"{url}/fermentation").json()
    assert detail["tilt_offset_points"] == pytest.approx(-3, abs=1)
    assert Decimal(detail["gravity"]) == Decimal("1.028")


def test_quiet_tilt_warns(authenticated_client, batch):
    client, url = authenticated_client, f"{LAB}/batches/{batch['id']}"
    link = client.post(f"{url}/tilt-link").json()["path"]
    client.post(link, json={"SG": "1.050", "Temp": "68"})
    assert client.get(f"{url}/fermentation").json()["warnings"] == []
    from brewing_api.application.fermentation import summarize
    from brewing_api.application.lab_readings import list_readings
    from brewing_api.domain.identity.models import User
    from brewing_api.domain.lab.models import LabBatch
    from brewing_api.platform.database import SessionLocal

    with SessionLocal() as db, frozen_clock(datetime.now(UTC) + timedelta(hours=8)):
        found = db.get(LabBatch, uuid.UUID(batch["id"]))
        readings = list_readings(db, db.get(User, found.owner_id), found.id)
        assert "tilt_quiet" in summarize(db, found, readings)["warnings"]


def test_earlier_batches_of_the_recipe_set_the_expectation(authenticated_client, batch):
    client = authenticated_client
    before = client.get(f"{LAB}/batches/{batch['id']}/fermentation").json()
    assert before["history_batches"] == 0
    client.post(
        f"{LAB}/batches",
        json={
            "recipe_version_id": batch["recipe_version_id"],
            "label": "Batch 11",
            "og": "1.050",
            "fg": "1.020",
        },
    )
    after = client.get(f"{LAB}/batches/{batch['id']}/fermentation").json()
    assert after["history_batches"] == 1
    assert Decimal(after["expected_fg"]) == Decimal("1.0240")


def test_old_worksheet_moves_to_the_menu(started_fermentation):
    client = started_fermentation["client"]
    old = started_fermentation["fermentation_session_id"]
    saved = client.post(
        f"/api/v1/fermentation-sessions/{old}/measurements",
        json={
            "operation_id": uuid.uuid4().hex,
            "stage_instance_id": started_fermentation["active_stage_id"],
            "measurement_type": "FERMENTATION_GRAVITY",
            "value": "1.040",
            "unit": "SG",
            "method": "HYDROMETER",
            "observed_at": datetime.now(UTC).isoformat(),
        },
    )
    assert saved.status_code == 201, saved.text
    assert [s["id"] for s in client.get(f"{LAB}/fermentations").json()["old_sessions"]] == [old]

    moved = client.post(f"{LAB}/batches/from-fermentation/{old}")
    assert moved.status_code == 201, moved.text
    menu = client.get(f"{LAB}/fermentations").json()
    assert menu["old_sessions"] == []
    assert [row["id"] for row in menu["batches"]] == [moved.json()["id"]]
    assert Decimal(menu["batches"][0]["gravity"]) == Decimal("1.040")
    assert client.post(f"{LAB}/batches/from-fermentation/{old}").status_code == 409


def test_fermentation_is_private(authenticated_client, batch):
    from fastapi.testclient import TestClient

    from brewing_api.main import app

    assert TestClient(app).get(f"{LAB}/fermentations").status_code == 401
    assert authenticated_client.get(f"{LAB}/batches/{uuid.uuid4()}/fermentation").status_code == 404
