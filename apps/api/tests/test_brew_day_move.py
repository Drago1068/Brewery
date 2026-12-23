"""Moving an open guided session to the brew-day screen, and the pitch button
that crashed when pressed twice."""

import uuid


def _command(client, session_id, **extra):
    revision = client.get(f"/api/v1/brew-sessions/{session_id}").json()["revision"]
    return {"operation_id": uuid.uuid4().hex, "expected_revision": revision, **extra}


def _measure(client, stage_id, kind, value, unit, method):
    response = client.post(
        f"/api/v1/brew-sessions/stages/{stage_id}/measurements",
        json={
            "measurement_type": kind,
            "value": value,
            "unit": unit,
            "method": method,
            "sample_temperature_c": "20",
            "temperature_compensated": True,
            "operation_id": uuid.uuid4().hex,
        },
    )
    assert response.status_code == 201, response.text


def test_recording_the_pitch_twice_is_refused_not_a_crash(authenticated_client, active_mash):
    session_id = active_mash["session_id"]
    url = f"/api/v1/brew-sessions/{session_id}/pitch-handoff"
    body = _command(authenticated_client, session_id, yeast_addition_note="US-05")
    assert authenticated_client.post(url, json=body).status_code == 201
    again = _command(authenticated_client, session_id, yeast_addition_note="US-05")
    response = authenticated_client.post(url, json=again)
    assert response.status_code == 409
    assert "already recorded" in response.json()["detail"]


def test_open_session_moves_with_its_readings_and_timer(authenticated_client, active_mash):
    client = authenticated_client
    session_id, stage_id = active_mash["session_id"], active_mash["stage_id"]
    _measure(client, stage_id, "MASH_PH", "5.42", "pH", "METER")
    _measure(client, stage_id, "MASH_REST_TEMPERATURE", "66.5", "degC", "PROBE")
    note = _command(client, session_id, body="Doughed in thick")
    assert client.post(f"/api/v1/brew-sessions/{session_id}/notes", json=note).status_code == 201

    moved = client.post(f"/api/v1/lab/batches/from-session/{session_id}")
    assert moved.status_code == 201, moved.text
    day = client.get(f"/api/v1/lab/batches/{moved.json()['id']}/brew-day").json()
    progress = day["progress"]
    assert float(progress["entries"]["mash_ph"]) == 5.42
    assert float(progress["entries"]["mash_temperature_c"]) == 66.5
    assert [n["text"] for n in progress["notes"].values()] == ["Doughed in thick"]
    assert "mash-in" in progress["done"]
    assert "mash-rest-0" in progress["timers"]

    # The old session is closed but still readable, and can't be moved again.
    old = client.get(f"/api/v1/brew-sessions/{session_id}").json()
    assert old["status"] == "ABORTED"
    assert client.get("/api/v1/brew-sessions/active").json() is None
    assert client.post(f"/api/v1/lab/batches/from-session/{session_id}").status_code == 409
