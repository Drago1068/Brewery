"""Tilt readings: per-batch logging link, form and JSON posts, units, auth."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from brewing_api.application.lab_readings import parse_tilt
from brewing_api.main import app

LAB = "/api/v1/lab"


@pytest.fixture
def device():
    """A separate client with no session cookie and no Origin, like the Tilt app."""
    return TestClient(app)


@pytest.fixture
def batch_id(authenticated_client, recipe_payload):
    version = authenticated_client.post("/api/v1/recipes", json=recipe_payload).json()["version_id"]
    response = authenticated_client.post(
        f"{LAB}/batches", json={"recipe_version_id": version, "label": "Tilt batch", "og": "1.060"}
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_tilt_app_form_post_lands_on_the_batch(authenticated_client, device, batch_id):
    link = authenticated_client.post(f"{LAB}/batches/{batch_id}/tilt-link").json()["path"]
    assert authenticated_client.post(f"{LAB}/batches/{batch_id}/tilt-link").json()["path"] == link

    response = device.post(
        link,
        data={"SG": "1.042", "Temp": "68", "Color": "RED", "Beer": "NEIPA", "Comment": ""},
    )
    assert response.status_code == 201, response.text
    response = device.post(link, json={"gravity": 1038, "temp": 19.5, "temp_unit": "C"})
    assert response.status_code == 201, response.text

    readings = authenticated_client.get(f"{LAB}/batches/{batch_id}/readings")
    assert readings.status_code == 200
    first, second = readings.json()
    assert Decimal(first["gravity"]) == Decimal("1.042")
    assert Decimal(first["temperature_c"]) == Decimal("20.00")
    assert first["device"] == "Tilt RED"
    assert Decimal(second["gravity"]) == Decimal("1.038")
    assert Decimal(second["temperature_c"]) == Decimal("19.50")


def test_unknown_or_renewed_link_is_refused(authenticated_client, device, batch_id):
    old = authenticated_client.post(f"{LAB}/batches/{batch_id}/tilt-link").json()["path"]
    new = authenticated_client.post(f"{LAB}/batches/{batch_id}/tilt-link?renew=true").json()["path"]
    assert new != old
    assert device.post(old, data={"SG": "1.040"}).status_code == 404
    assert device.post(new, data={"SG": "1.040"}).status_code == 201


def test_bad_readings_are_rejected(authenticated_client, device, batch_id):
    link = authenticated_client.post(f"{LAB}/batches/{batch_id}/tilt-link").json()["path"]
    assert device.post(link, data={"SG": "2.5"}).status_code == 422
    assert device.post(link, data={"Color": "RED"}).status_code == 422
    assert (
        device.post(link, content=b"[1]", headers={"content-type": "application/json"}).status_code
        == 422
    )


def test_readings_need_login(device, batch_id):
    assert device.get(f"{LAB}/batches/{batch_id}/readings").status_code == 401


def test_parse_converts_fahrenheit_and_ignores_sender_clock():
    from brewing_api.platform.time import utc_now

    parsed = parse_tilt({"SG": "1.050", "Temp": "212", "Timepoint": "45000.5"})
    assert parsed["temperature_c"] == Decimal("100.00")
    assert abs((utc_now() - parsed["taken_at"]).total_seconds()) < 5
