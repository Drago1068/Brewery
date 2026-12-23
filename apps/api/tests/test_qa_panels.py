"""QA tasting panels: true-to-brand pass/fail and triangle tests."""

from brewing_api.application.qa_panels import TRIANGLE_ORDERS, triangle_critical, triangle_seats
from tests.test_lab import LAB, batch_id, version_id  # noqa: F401


def _panel(client, batch, **body):
    response = client.post(f"{LAB}/batches/{batch}/qa-panels", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def _answer(client, panel, **body):
    return client.post(f"{LAB}/qa-panels/{panel['id']}/responses", json=body)


def test_triangle_critical_numbers_match_the_published_table():
    # ASTM E1885 / ISO 4120 table, alpha 0.05
    assert [triangle_critical(n) for n in (5, 6, 9, 12, 18, 24, 30)] == [4, 5, 6, 8, 10, 13, 15]
    assert triangle_critical(3) == 3
    assert triangle_critical(2) is None


def test_triangle_seats_are_balanced_and_coded():
    seats = triangle_seats(12)
    assert [s["seat"] for s in seats] == list(range(1, 13))
    orders = ["".join(c["sample"] for c in s["cups"]) for s in seats]
    assert all(orders.count(order) == 2 for order in TRIANGLE_ORDERS)
    codes = [c["code"] for s in seats for c in s["cups"]]
    assert len(codes) == len(set(codes)) == 36
    for seat in seats:
        odd = [c for c in seat["cups"] if c["code"] == seat["odd_code"]][0]
        same = [c for c in seat["cups"] if c["code"] != seat["odd_code"]]
        assert same[0]["sample"] == same[1]["sample"] != odd["sample"]


def test_true_to_brand_passes_then_fails_on_a_flagged_off_flavor(authenticated_client, batch_id):  # noqa: F811
    panel = _panel(authenticated_client, batch_id, kind="true_to_brand", pass_percent=75)
    assert panel["title"] == "True to brand: Batch 12"
    assert panel["summary"]["result"] == "waiting"
    assert panel["brand"]["recipe"]
    for taster, ttb in (("Ana", True), ("Ben", True), ("Cy", True), ("Di", False)):
        body = _answer(authenticated_client, panel, taster=taster, true_to_brand=ttb).json()
    assert body["summary"]["percent"] == 75
    assert body["summary"]["result"] == "pass"
    for taster in ("Ed", "Flo"):
        body = _answer(
            authenticated_client,
            panel,
            taster=taster,
            true_to_brand=True,
            off_flavors=["diacetyl", "diacetyl"],
        ).json()
    assert body["summary"]["off_flavors"] == {"diacetyl": 2}
    assert body["summary"]["flagged_off_flavors"] == ["diacetyl"]
    assert body["summary"]["result"] == "fail"
    assert "diacetyl" in body["summary"]["message"]
    listed = authenticated_client.get(f"{LAB}/qa-panels", params={"batch_id": batch_id}).json()
    assert listed[0]["summary"]["responses"] == 6 and "responses" not in listed[0]
    missing = _answer(authenticated_client, panel, taster="Gus")
    assert missing.status_code == 400


def test_triangle_scores_seats_and_refuses_repeats(authenticated_client, batch_id):  # noqa: F811
    panel = _panel(
        authenticated_client, batch_id, kind="triangle", seats=6, compare_label="Batch 11 (gold)"
    )
    assert panel["setup"]["sample_b"] == "Batch 11 (gold)"
    seats = panel["setup"]["seats"]
    assert len(seats) == 6
    for plan in seats[:5]:
        response = _answer(
            authenticated_client,
            panel,
            taster=f"T{plan['seat']}",
            seat=plan["seat"],
            picked_code=plan["odd_code"],
        )
        assert response.status_code == 201, response.text
    body = response.json()
    assert body["summary"]["correct"] == 5 and body["summary"]["needed"] == 4
    assert body["summary"]["result"] == "different"
    assert all(s["answered"] for s in body["setup"]["seats"][:5])
    again = _answer(
        authenticated_client, panel, taster="X", seat=1, picked_code=seats[0]["odd_code"]
    )
    assert again.status_code == 409
    wrong_cup = _answer(authenticated_client, panel, taster="Y", seat=6, picked_code="000")
    assert wrong_cup.status_code == 400
    closed = authenticated_client.patch(
        f"{LAB}/qa-panels/{panel['id']}", json={"status": "closed"}
    ).json()
    assert closed["status"] == "closed"
    late = _answer(
        authenticated_client, panel, taster="Z", seat=6, picked_code=seats[5]["odd_code"]
    )
    assert late.status_code == 409


def test_triangle_needs_something_to_compare(authenticated_client, batch_id):  # noqa: F811
    response = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/qa-panels", json={"kind": "triangle"}
    )
    assert response.status_code == 400
    same = authenticated_client.post(
        f"{LAB}/batches/{batch_id}/qa-panels",
        json={"kind": "triangle", "compare_batch_id": batch_id},
    )
    assert same.status_code == 400


def test_panels_are_private_and_deletable(authenticated_client, batch_id):  # noqa: F811
    panel = _panel(authenticated_client, batch_id, kind="true_to_brand")
    missing = "00000000-0000-0000-0000-000000000000"
    assert authenticated_client.get(f"{LAB}/qa-panels/{missing}").status_code == 404
    assert (
        authenticated_client.post(
            f"{LAB}/batches/{missing}/qa-panels", json={"kind": "true_to_brand"}
        ).status_code
        == 404
    )
    assert authenticated_client.delete(f"{LAB}/qa-panels/{panel['id']}").status_code == 204
    assert authenticated_client.get(f"{LAB}/qa-panels/{panel['id']}").status_code == 404
