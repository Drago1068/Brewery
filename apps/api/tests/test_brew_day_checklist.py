from decimal import Decimal
from types import SimpleNamespace

from brewing_api.application.brew_day_checklist import build_steps, main_rest_key
from brewing_api.application.planned_vs_actual import planned_vs_actual

LAB = "/api/v1/lab"


def _version(**extra):
    base = dict(
        calculation_outputs={
            "og": "1.060",
            "fg_estimate": "1.012",
            "abv_percent_estimate": "6.3",
            "batch_liters": "40",
            "strike_liters": "30",
            "strike_temperature_c": "74",
            "sparge_liters": "25",
            "pre_boil_liters": "50",
            "post_boil_liters": "42",
        },
        equipment_snapshot={"brewhouse_efficiency": "0.72", "kettle_loss_liters": "3"},
        batch_size_liters=Decimal("40"),
        boil_duration_minutes=60,
        target_mash_temperature=Decimal("152"),
        mash_temperature_unit="degF",
        planned_mash_duration_minutes=60,
        target_mash_ph=Decimal("5.3"),
    )
    base.update(extra)
    return SimpleNamespace(**base)


def _line(name, category, stage, amount="100", minutes=None):
    line = SimpleNamespace(
        amount=Decimal(amount),
        unit="g",
        use_stage=stage,
        timing_minutes=minutes,
        whirlpool_temperature_c=None,
    )
    return line, SimpleNamespace(name=name, category=category)


def test_steps_follow_the_brew_day_in_order():
    lines = [
        _line("Pale malt", "FERMENTABLE", "MASH", "9000"),
        _line("Gypsum", "WATER_ADDITION", "MASH", "5"),
        _line("Citra", "HOP", "WHIRLPOOL", "200", 20),
        _line("Magnum", "HOP", "BOIL", "30", 60),
        _line("Whirlfloc", "MISCELLANEOUS", "BOIL", "2"),
        _line("Mosaic", "HOP", "BOIL", "50", 10),
        _line("Fruit", "HOP", "BOIL", "50", 0),
        _line("Columbus", "HOP", "FIRST_WORT", "20", 60),
        _line("US-05", "YEAST", "FERMENTATION", "2"),
        _line("Citra", "HOP", "DRY_HOP", "300", 4320),
    ]
    mash = [
        SimpleNamespace(
            step_type="MASH",
            name="Saccharification",
            duration_minutes=60,
            temperature_c=Decimal("66.7"),
        ),
        SimpleNamespace(
            step_type="MASH", name="Mash out", duration_minutes=10, temperature_c=Decimal("75.6")
        ),
        SimpleNamespace(step_type="BOIL", name="Boil", duration_minutes=60, temperature_c=None),
    ]
    steps = build_steps(_version(), mash, lines)
    keys = [step["key"] for step in steps]
    assert keys[:5] == ["strike-water", "mash-in", "mash-rest-0", "mash-rest-1", "lauter"]
    assert keys[-4:] == ["flameout", "chill", "pitch", "later"]
    by_key = {step["key"]: step for step in steps}
    assert [i["name"] for i in by_key["strike-water"]["items"]] == ["Gypsum"]
    assert by_key["strike-water"]["volume_liters"] == "30"
    assert [i["name"] for i in by_key["mash-in"]["items"]] == ["Pale malt"]
    assert by_key["mash-rest-0"]["timer_minutes"] == 60
    assert by_key["mash-rest-0"]["measure"] == ["mash_ph", "mash_gravity"]
    assert [i["name"] for i in by_key["lauter"]["items"]] == ["Columbus"]
    assert by_key["boil-start"]["timer_minutes"] == 60
    additions = [(s["title"], s["boil_minute"]) for s in steps if s["key"].startswith("boil-add")]
    # Longest first, flameout hops at 0, untimed items last for the brewer to place.
    assert additions == [
        ("Add Magnum", 60),
        ("Add Mosaic", 10),
        ("Add Fruit", 0),
        ("Add Whirlfloc", None),
    ]
    assert by_key["flameout"]["title"] == "Flameout and whirlpool"
    assert by_key["chill"]["measure"] == ["og", "fermenter_volume_liters"]
    assert [i["name"] for i in by_key["pitch"]["items"]] == ["US-05"]
    assert [i["name"] for i in by_key["later"]["items"]] == ["Citra"]


def test_mash_out_and_whirlpool_timers():
    whirlpool = [_line("Citra", "HOP", "WHIRLPOOL", "200", 20)]
    by_key = {step["key"]: step for step in build_steps(_version(), [], whirlpool)}
    # Not in the recipe, so offered as an optional step at 168 F.
    assert by_key["mash-out"]["optional"] is True
    assert by_key["mash-out"]["timer_minutes"] == 10
    assert by_key["flameout"]["timer_minutes"] == 20
    in_recipe = [
        SimpleNamespace(
            step_type="MASH", name="Mash Out", duration_minutes=5, temperature_c=Decimal("76")
        )
    ]
    assert not any(s["key"] == "mash-out" for s in build_steps(_version(), in_recipe, []))


def test_main_rest_is_the_long_conversion_rest():
    def rest(name, minutes, temperature):
        return SimpleNamespace(
            step_type="MASH",
            name=name,
            duration_minutes=minutes,
            temperature_c=Decimal(temperature),
        )

    steps = build_steps(
        _version(),
        [rest("Protein", 90, "50"), rest("Sacch", 60, "66.7"), rest("Out", 10, "76")],
        [],
    )
    assert main_rest_key(steps) == "mash-rest-1"


def test_single_infusion_from_the_recipe_targets_when_no_mash_steps():
    steps = build_steps(_version(), [], [])
    rest = next(step for step in steps if step["key"] == "mash-rest-0")
    assert rest["timer_minutes"] == 60
    assert abs(Decimal(rest["temperature_c"]) - Decimal("66.667")) < Decimal("0.01")
    assert not any(step["key"] == "later" for step in steps)


def test_preboil_rows_in_planned_vs_actual():
    batch = SimpleNamespace(
        og=Decimal("1.058"),
        fg=None,
        fermenter_volume_liters=Decimal("40"),
        brew_day={"entries": {"preboil_gravity": "1.048", "preboil_volume_liters": "52"}},
    )
    rows = {row["metric"]: row for row in planned_vs_actual(_version(), batch)["rows"]}
    # 60 points x (42 + 3 L in the kettle at the end) / 50 L pre-boil = 54 points
    assert rows["preboil_gravity"]["planned"] == "1.0540"
    assert rows["preboil_gravity"]["status"] == "warn"
    assert rows["preboil_volume_liters"]["status"] == "ok"


def _batch(client, recipe_payload):
    version = client.post("/api/v1/recipes", json=recipe_payload).json()["version_id"]
    return client.post(
        f"{LAB}/batches", json={"recipe_version_id": version, "label": "Brew day"}
    ).json()


def test_checklist_progress_and_readings(authenticated_client, recipe_payload):
    batch = _batch(authenticated_client, recipe_payload)
    url = f"{LAB}/batches/{batch['id']}/brew-day"
    loaded = authenticated_client.get(url)
    assert loaded.status_code == 200
    assert loaded.json()["progress"] == {
        section: {}
        for section in ("done", "timers", "paused", "entries", "readings", "extra", "notes")
    }
    assert any(step["key"] == "boil-start" for step in loaded.json()["steps"])

    changed = authenticated_client.patch(
        url,
        json={
            "done": {"strike-water": "2026-12-19T14:00:00Z"},
            "timers": {"boil-start": "2026-12-19T16:00:00Z"},
            "entries": {"og": "1.056", "fermenter_volume_liters": "38.5", "mash_ph": "5.32"},
            "today": "2026-12-19",
        },
    )
    assert changed.status_code == 200, changed.text
    progress = changed.json()["progress"]
    assert set(progress["done"]) == {"strike-water"}
    assert progress["entries"]["mash_ph"] == "5.32"

    detail = authenticated_client.get(f"{LAB}/batches/{batch['id']}").json()
    assert detail["batch"]["og"] == "1.0560"
    assert Decimal(detail["batch"]["fermenter_volume_liters"]) == Decimal("38.5")
    assert detail["batch"]["brew_date"] == "2026-12-19"

    # null clears: untick a step, stop a timer, remove a reading
    cleared = authenticated_client.patch(
        url,
        json={
            "done": {"strike-water": None},
            "timers": {"boil-start": None},
            "entries": {"og": None},
        },
    ).json()
    assert cleared["progress"]["done"] == {}
    assert cleared["progress"]["timers"] == {}
    assert "og" not in cleared["progress"]["entries"]
    assert authenticated_client.get(f"{LAB}/batches/{batch['id']}").json()["batch"]["og"] is None


def test_bad_readings_are_refused(authenticated_client, recipe_payload):
    batch = _batch(authenticated_client, recipe_payload)
    url = f"{LAB}/batches/{batch['id']}/brew-day"
    assert authenticated_client.patch(url, json={"entries": {"og": "1.6"}}).status_code == 422
    assert authenticated_client.patch(url, json={"entries": {"color": "5"}}).status_code == 422
    missing = "00000000-0000-0000-0000-000000000000"
    assert authenticated_client.get(f"{LAB}/batches/{missing}/brew-day").status_code == 404


def test_designed_recipe_end_to_end(authenticated_client):
    from test_phase2_core import create_foundation

    equipment, _location, (malt, hop, yeast) = create_foundation(authenticated_client)
    design = authenticated_client.post(
        "/api/v1/recipe-designs",
        json={
            "name": "Checklist Pale",
            "equipment_profile_id": equipment["id"],
            "batch_size_liters": "40",
            "ingredients": [
                {"ingredient_id": malt["id"], "amount": "9000", "unit": "g", "use_stage": "MASH"},
                {
                    "ingredient_id": hop["id"],
                    "amount": "40",
                    "unit": "g",
                    "use_stage": "BOIL",
                    "timing_minutes": 60,
                },
                {
                    "ingredient_id": yeast["id"],
                    "amount": "2",
                    "unit": "each",
                    "use_stage": "FERMENTATION",
                },
            ],
            "process_steps": [
                {
                    "step_type": "MASH",
                    "sequence": 1,
                    "name": "Saccharification",
                    "duration_minutes": 60,
                    "temperature_c": "66.7",
                },
                {"step_type": "BOIL", "sequence": 2, "name": "Boil", "duration_minutes": 60},
            ],
        },
    )
    assert design.status_code == 201, design.text
    version_id = design.json()["version_id"]
    batch = authenticated_client.post(
        f"{LAB}/batches", json={"recipe_version_id": version_id, "label": "B1"}
    ).json()
    url = f"{LAB}/batches/{batch['id']}/brew-day"
    body = authenticated_client.get(url).json()
    by_key = {step["key"]: step for step in body["steps"]}
    assert Decimal(by_key["strike-water"]["volume_liters"]) > 0
    assert by_key["mash-rest-0"]["title"] == "Saccharification"
    assert by_key["boil-add-0"]["boil_minute"] == 60
    assert by_key["pitch"]["items"][0]["name"] == "US-05"

    after = authenticated_client.patch(
        url, json={"entries": {"preboil_gravity": "1.040", "preboil_volume_liters": "48"}}
    ).json()
    rows = {row["metric"]: row for row in after["planned_vs_actual"]["rows"]}
    assert rows["preboil_gravity"]["planned"] is not None
    assert rows["preboil_gravity"]["actual"] == "1.040"
    assert rows["preboil_volume_liters"]["actual"] == "48"


def test_alarm_events_for_running_boil():
    from datetime import UTC, datetime, timedelta

    from brewing_api.application.brew_day_checklist import alarm_events

    start = datetime(2026, 12, 19, 16, 0, tzinfo=UTC)
    hop = {"name": "Citra", "amount": "56.699", "unit": "g"}
    steps = [
        {"key": "mash-rest-0", "phase": "mash", "title": "Mash rest", "timer_minutes": 60},
        {
            "key": "boil-start",
            "phase": "boil",
            "title": "Boil",
            "timer_minutes": 60,
            "is_boil": True,
        },
        {
            "key": "boil-add-0",
            "phase": "boil",
            "title": "Add Magnum",
            "boil_minute": 60,
            "items": [hop],
        },
        {
            "key": "boil-add-1",
            "phase": "boil",
            "title": "Add Citra",
            "boil_minute": 10,
            "items": [hop],
        },
        {"key": "boil-add-2", "phase": "boil", "title": "Add Whirlfloc", "boil_minute": None},
    ]
    progress = {
        "timers": {"boil-start": start.isoformat(), "mash-rest-0": start.isoformat()},
        "done": {"mash-rest-0": start.isoformat()},
    }
    events = alarm_events(steps, progress, start + timedelta(minutes=1))
    assert [(key, title) for key, _, title in events] == [
        ("boil-add-1", "Add 2.00 oz Citra"),
        ("boil-start", "Boil done: flameout"),
    ]
    assert events[0][1] == start + timedelta(minutes=50)


def test_alarms_calendar_file(authenticated_client, recipe_payload):
    batch = _batch(authenticated_client, recipe_payload)
    url = f"{LAB}/batches/{batch['id']}/brew-day"
    from datetime import UTC, datetime

    authenticated_client.patch(url, json={"timers": {"boil-start": datetime.now(UTC).isoformat()}})
    response = authenticated_client.get(f"{url}/alarms.ics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/calendar")
    body = response.text
    assert body.startswith("BEGIN:VCALENDAR")
    assert "SUMMARY:Boil done: flameout (Brew day)" in body
    assert "TRIGGER:PT0S" in body


def test_mash_readings_pause_extra_timers_and_notes(authenticated_client, recipe_payload):
    batch = _batch(authenticated_client, recipe_payload)
    url = f"{LAB}/batches/{batch['id']}/brew-day"
    reading = {"step": "mash-rest-0", "at": "2026-12-19T14:10:00Z"}

    def patch(**change):
        response = authenticated_client.patch(url, json=change)
        assert response.status_code == 200, response.text
        return response.json()["progress"]

    progress = patch(
        readings={
            "a": {**reading, "temperature_c": "66"},
            "b": {**reading, "temperature_c": "67"},
            "c": {**reading, "step": "mash-out", "temperature_c": "76"},
        }
    )
    assert len(progress["readings"]) == 3
    # The batch's mash temperature is the average over the main rest only.
    assert progress["entries"]["mash_temperature_c"] == "66.50"
    assert patch(readings={"b": None})["entries"]["mash_temperature_c"] == "66.00"
    assert "mash_temperature_c" not in patch(readings={"a": None})["entries"]

    started, paused = "2026-12-19T14:00:00Z", "2026-12-19T14:20:00Z"
    progress = patch(
        extra={"x1": {"name": "Vorlauf", "minutes": 15}},
        timers={"x1": started, "mash-rest-0": started},
        paused={"mash-rest-0": paused},
        notes={"n1": {"at": paused, "text": "Stuck sparge, added rice hulls"}},
    )
    assert set(progress["paused"]) == {"mash-rest-0"}
    assert progress["notes"]["n1"]["text"].startswith("Stuck")
    # Stopping a timer also clears its pause; removing an added timer stops it.
    progress = patch(timers={"mash-rest-0": None}, extra={"x1": None})
    assert progress["paused"] == {} and progress["timers"] == {}
    bad = {"readings": {"z": {**reading, "temperature_c": "150"}}}
    assert authenticated_client.patch(url, json=bad).status_code == 422


def test_paused_timers_have_no_calendar_alarm():
    from datetime import UTC, datetime, timedelta

    from brewing_api.application.brew_day_checklist import alarm_events

    start = datetime(2026, 12, 19, 16, 0, tzinfo=UTC)
    boil = {
        "key": "boil-start",
        "phase": "boil",
        "title": "Boil",
        "timer_minutes": 60,
        "is_boil": True,
    }
    hop = {"key": "boil-add-0", "phase": "boil", "title": "Add Citra", "boil_minute": 10}
    progress = {
        "timers": {"boil-start": start.isoformat(), "x1": start.isoformat()},
        "paused": {"boil-start": start.isoformat()},
        "extra": {"x1": {"name": "Hop stand", "minutes": 20}},
    }
    events = alarm_events([boil, hop], progress, start + timedelta(minutes=1))
    assert [(key, title) for key, _, title in events] == [("x1", "Hop stand done")]


def test_fermentation_readings_by_hand(authenticated_client, recipe_payload):
    batch = _batch(authenticated_client, recipe_payload)
    url = f"{LAB}/batches/{batch['id']}/readings"
    assert authenticated_client.post(url, json={}).status_code == 422
    created = authenticated_client.post(url, json={"gravity": "1.020", "temperature_c": "19.5"})
    assert created.status_code == 201, created.text
    assert authenticated_client.get(url).json()[0]["source"] == "manual"
    reading = f"{url}/{created.json()['id']}"
    assert authenticated_client.delete(reading).status_code == 204
    assert authenticated_client.delete(reading).status_code == 404
    assert authenticated_client.get(url).json() == []
