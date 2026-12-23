from decimal import Decimal

from test_phase2_core import create_foundation

API = "/api/v1"


def _batch(client):
    equipment, _location, (malt, hop, yeast) = create_foundation(client)
    design = client.post(
        f"{API}/recipe-designs",
        json={
            "name": "Stock Pale",
            "equipment_profile_id": equipment["id"],
            "batch_size_liters": "40",
            "ingredients": [
                {"ingredient_id": malt["id"], "amount": "9000", "unit": "g", "use_stage": "MASH"},
                {
                    "ingredient_id": hop["id"],
                    "amount": "30",
                    "unit": "g",
                    "use_stage": "BOIL",
                    "timing_minutes": 60,
                },
                {
                    "ingredient_id": hop["id"],
                    "amount": "20",
                    "unit": "g",
                    "use_stage": "BOIL",
                    "timing_minutes": 10,
                },
                {
                    "ingredient_id": yeast["id"],
                    "amount": "2",
                    "unit": "each",
                    "use_stage": "FERMENTATION",
                },
            ],
        },
    )
    assert design.status_code == 201, design.text
    batch = client.post(
        f"{API}/lab/batches",
        json={"recipe_version_id": design.json()["version_id"], "label": "B1"},
    ).json()
    return batch, malt, hop, yeast


def _on_hand(client, ingredient_id):
    rows = client.get(f"{API}/stock").json()
    return Decimal(next(r for r in rows if r["ingredient_id"] == ingredient_id)["on_hand"])


def test_count_and_add(authenticated_client):
    _equipment, _location, (malt, _hop, _yeast) = create_foundation(authenticated_client)
    url = f"{API}/stock/{malt['id']}"
    assert _on_hand(authenticated_client, malt["id"]) == 0
    added = authenticated_client.post(url, json={"mode": "add", "amount": "22679.6"})
    assert added.status_code == 200, added.text
    assert Decimal(added.json()["on_hand"]) == Decimal("22679.6")
    counted = authenticated_client.post(url, json={"mode": "count", "amount": "20000"})
    assert Decimal(counted.json()["on_hand"]) == Decimal("20000")
    assert _on_hand(authenticated_client, malt["id"]) == Decimal("20000")
    # Counting to zero is allowed; counting the same amount again is refused.
    assert authenticated_client.post(url, json={"mode": "count", "amount": "0"}).status_code == 200
    assert authenticated_client.post(url, json={"mode": "count", "amount": "0"}).status_code == 400
    assert authenticated_client.post(url, json={"mode": "add", "amount": "0"}).status_code == 400
    assert authenticated_client.post(url, json={"mode": "add", "amount": "-1"}).status_code == 422


def test_shopping_list_take_and_undo(authenticated_client):
    batch, malt, hop, yeast = _batch(authenticated_client)
    authenticated_client.post(f"{API}/stock/{malt['id']}", json={"mode": "add", "amount": "20000"})
    authenticated_client.post(f"{API}/stock/{hop['id']}", json={"mode": "add", "amount": "40"})
    url = f"{API}/lab/batches/{batch['id']}/stock"

    listed = authenticated_client.get(url).json()
    lines = {line["name"]: line for line in listed["lines"]}
    assert listed["taken"] is False
    assert Decimal(lines["Cascade"]["needed"]) == 50  # two additions of the same hop
    assert Decimal(lines["Cascade"]["short"]) == 10
    assert Decimal(lines["US-05"]["short"]) == 2
    assert Decimal(lines["Pale Malt"]["short"]) == 0

    taken = authenticated_client.post(f"{url}/take")
    assert taken.status_code == 200, taken.text
    assert taken.json()["taken"] is True
    assert _on_hand(authenticated_client, malt["id"]) == Decimal("11000")
    assert _on_hand(authenticated_client, hop["id"]) == 0  # took what there was
    assert _on_hand(authenticated_client, yeast["id"]) == 0
    assert authenticated_client.post(f"{url}/take").status_code == 409

    undone = authenticated_client.post(f"{url}/undo")
    assert undone.status_code == 200
    assert undone.json()["taken"] is False
    assert _on_hand(authenticated_client, malt["id"]) == Decimal("20000")
    assert _on_hand(authenticated_client, hop["id"]) == Decimal("40")
    assert authenticated_client.post(f"{url}/undo").status_code == 409
    # Can be taken again after an undo.
    assert authenticated_client.post(f"{url}/take").status_code == 200


def test_nothing_in_stock_and_unknown(authenticated_client):
    batch, _malt, _hop, _yeast = _batch(authenticated_client)
    take = authenticated_client.post(f"{API}/lab/batches/{batch['id']}/stock/take")
    assert take.status_code == 400
    missing = "00000000-0000-0000-0000-000000000000"
    assert authenticated_client.get(f"{API}/lab/batches/{missing}/stock").status_code == 404
    response = authenticated_client.post(
        f"{API}/stock/{missing}", json={"mode": "add", "amount": "1"}
    )
    assert response.status_code == 404


def test_lots_oldest_first_counts_and_batch_record(authenticated_client):
    batch, malt, _hop, _yeast = _batch(authenticated_client)
    lots = f"{API}/stock/{malt['id']}/lots"
    first = authenticated_client.post(
        lots,
        json={
            "amount": "5000",
            "supplier": "Rahr",
            "purchase_date": "2026-10-01",
            "cost": "11.00",
            "lot_code": "R-OLD",
            "notes": "Crushes fine",
        },
    )
    assert first.status_code == 201, first.text
    authenticated_client.post(
        lots,
        json={
            "amount": "10000",
            "supplier": "Country Malt",
            "purchase_date": "2026-12-01",
            "cost": "30.00",
            "lot_code": "C-NEW",
        },
    )
    detail = authenticated_client.get(f"{API}/stock/{malt['id']}").json()
    assert Decimal(detail["on_hand"]) == 15000
    assert [lot["lot_code"] for lot in detail["lots"]] == ["C-NEW", "R-OLD"]
    assert detail["lots"][1]["supplier"] == "Rahr"
    # Latest purchase sets the price: $30 / 10 kg.
    assert Decimal(detail["price_per_unit"]) == Decimal("0.003")
    duplicate = authenticated_client.post(lots, json={"amount": "1", "lot_code": "R-OLD"})
    assert duplicate.status_code == 400

    # A lower count comes off the oldest lot first.
    authenticated_client.post(
        f"{API}/stock/{malt['id']}", json={"mode": "count", "amount": "14000"}
    )
    remaining = {
        lot["lot_code"]: Decimal(lot["remaining"])
        for lot in authenticated_client.get(f"{API}/stock/{malt['id']}").json()["lots"]
    }
    assert remaining == {"R-OLD": 4000, "C-NEW": 10000}

    # Brewing takes 9 kg: the 4 kg left of the old lot, then 5 kg of the new one.
    taken = authenticated_client.post(f"{API}/lab/batches/{batch['id']}/stock/take").json()
    malt_line = next(line for line in taken["lines"] if line["name"] == "Pale Malt")
    assert {lot["lot_code"]: Decimal(lot["amount"]) for lot in malt_line["lots"]} == {
        "R-OLD": 4000,
        "C-NEW": 5000,
    }
    detail = authenticated_client.get(f"{API}/stock/{malt['id']}").json()
    assert {lot["lot_code"]: Decimal(lot["remaining"]) for lot in detail["lots"]} == {
        "R-OLD": 0,
        "C-NEW": 5000,
    }
    assert any(entry["batch"] == "B1" for entry in detail["history"])

    authenticated_client.post(f"{API}/lab/batches/{batch['id']}/stock/undo")
    detail = authenticated_client.get(f"{API}/stock/{malt['id']}").json()
    assert {lot["lot_code"]: Decimal(lot["remaining"]) for lot in detail["lots"]} == {
        "R-OLD": 4000,
        "C-NEW": 10000,
    }

    lot_id = detail["lots"][0]["id"]
    noted = authenticated_client.patch(
        f"{API}/stock/lots/{lot_id}", json={"notes": "Slightly stale", "supplier": "MoreBeer"}
    )
    assert noted.status_code == 200
    assert noted.json()["lots"][0]["notes"] == "Slightly stale"
    assert noted.json()["lots"][0]["supplier"] == "MoreBeer"


def test_ingredient_details_and_specs(authenticated_client):
    _equipment, _location, (malt, hop, _yeast) = create_foundation(authenticated_client)
    url = f"{API}/stock/{hop['id']}"
    updated = authenticated_client.patch(
        url,
        json={
            "manufacturer": "Yakima Chief",
            "notes": "Tropical, citrus",
            "specs": {"origin": "US", "alpha_acid_percent": "12.5", "hsi_percent": ""},
        },
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["manufacturer"] == "Yakima Chief"
    assert body["specs"]["origin"] == "US"
    assert body["specs"]["alpha_acid_percent"] == "12.5"
    assert (
        authenticated_client.patch(url, json={"specs": {"color_lovibond": "3"}}).status_code == 422
    )
    bad = authenticated_client.patch(url, json={"specs": {"alpha_acid_percent": "lots"}})
    assert bad.status_code == 422
    assert (
        authenticated_client.patch(url, json={"specs": {"alpha_acid_percent": ""}}).status_code
        == 422
    )
    alpha_on_malt = authenticated_client.post(
        f"{API}/stock/{malt['id']}/lots", json={"amount": "1000", "hop_alpha_acid_percent": "5"}
    )
    assert alpha_on_malt.status_code == 422
    listed = next(
        r for r in authenticated_client.get(f"{API}/stock").json() if r["name"] == "Cascade"
    )
    assert listed["manufacturer"] == "Yakima Chief"


def test_reorder_level_marks_low_stock(authenticated_client):
    _equipment, _location, (_malt, hop, _yeast) = create_foundation(authenticated_client)
    url = f"{API}/stock/{hop['id']}"
    authenticated_client.post(url, json={"mode": "count", "amount": "100"})
    body = authenticated_client.patch(url, json={"reorder_at": "200"}).json()
    assert body["reorder_at"] == "200" and body["low"] is True
    authenticated_client.post(url, json={"mode": "add", "amount": "500"})
    row = next(r for r in authenticated_client.get(f"{API}/stock").json() if r["name"] == "Cascade")
    assert row["low"] is False
    cleared = authenticated_client.patch(url, json={"reorder_at": None}).json()
    assert cleared["reorder_at"] is None and cleared["low"] is False
    assert authenticated_client.patch(url, json={"reorder_at": "-1"}).status_code == 422


def test_beersmith_library_upload_by_file_or_zip(authenticated_client):
    import base64
    import io
    import zipfile

    from test_beersmith_catalog import GRAIN, HOPS

    def encoded(raw: bytes) -> str:
        return base64.b64encode(raw).decode()

    url = f"{API}/stock/beersmith-import"
    first = authenticated_client.post(
        url, json={"files": [{"name": "my grains.bsmx", "content_base64": encoded(GRAIN.encode())}]}
    )
    assert first.status_code == 200, first.text
    assert first.json()["files"] == ["Grain.bsmx"]
    assert first.json()["opening_lots"] == 1

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("BeerSmith3/Grain.bsmx", GRAIN.replace("800.0", "100.0"))
        archive.writestr("BeerSmith3/Hops.bsmx", HOPS)
    second = authenticated_client.post(
        url, json={"files": [{"name": "backup.zip", "content_base64": encoded(buffer.getvalue())}]}
    ).json()
    assert second["files"] == ["Grain.bsmx", "Hops.bsmx"]
    assert (second["inventory_updated"], second["opening_lots"]) == (1, 1)

    junk = authenticated_client.post(
        url, json={"files": [{"name": "notes.txt", "content_base64": encoded(b"hello")}]}
    )
    assert junk.status_code == 400
    evil = authenticated_client.post(
        url,
        json={
            "files": [
                {"name": "x.bsmx", "content_base64": encoded(b'<!DOCTYPE x [<!ENTITY a "b">]>')}
            ]
        },
    )
    assert evil.status_code == 400
