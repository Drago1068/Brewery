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
