from decimal import Decimal
from types import SimpleNamespace

from brewing_api.application.planned_vs_actual import planned_vs_actual


def _version(**outputs):
    base = {
        "og": "1.060",
        "fg_estimate": "1.012",
        "abv_percent_estimate": "6.3",
        "batch_liters": "40",
    }
    base.update(outputs)
    return SimpleNamespace(
        calculation_outputs=base,
        batch_size_liters=Decimal("40"),
        equipment_snapshot={"brewhouse_efficiency": "0.72000"},
    )


def _batch(og=None, fg=None, volume=None):
    return SimpleNamespace(
        og=None if og is None else Decimal(og),
        fg=None if fg is None else Decimal(fg),
        fermenter_volume_liters=None if volume is None else Decimal(volume),
    )


def test_bands_and_implied_efficiency():
    result = planned_vs_actual(_version(), _batch("1.054", "1.013", "37.6"))
    rows = {row["metric"]: row for row in result["rows"]}
    assert rows["og"]["status"] == "warn"  # 6 points low
    assert rows["fg"]["status"] == "ok"
    assert rows["volume_liters"]["status"] == "warn"  # 6% short
    implied = Decimal(result["efficiency"]["implied_percent"])
    # 72% x (54 x 37.6) / (60 x 40) = 60.912%
    assert abs(implied - Decimal("60.912")) < Decimal("0.01")
    assert result["efficiency"]["volume_assumed"] is False
    assert result["efficiency"]["plausible"] is True


def test_impossible_efficiency_is_flagged():
    result = planned_vs_actual(_version(), _batch("1.060", "1.012", "80"))
    assert result["efficiency"]["plausible"] is False


def test_missing_measurements_and_assumed_volume():
    result = planned_vs_actual(_version(), _batch(og="1.060"))
    rows = {row["metric"]: row for row in result["rows"]}
    assert rows["fg"]["status"] == "missing"
    assert rows["volume_liters"]["status"] == "missing"
    assert result["efficiency"]["volume_assumed"] is True
    assert Decimal(result["efficiency"]["implied_percent"]) == Decimal("72.000")


def test_no_calculations_means_no_efficiency():
    version = SimpleNamespace(
        calculation_outputs={}, batch_size_liters=None, equipment_snapshot=None
    )
    result = planned_vs_actual(version, _batch("1.050", "1.010"))
    assert result["efficiency"] is None
    assert all(row["status"] == "missing" for row in result["rows"])


def test_batch_detail_includes_comparison(authenticated_client, recipe_payload):
    version = authenticated_client.post("/api/v1/recipes", json=recipe_payload).json()["version_id"]
    batch = authenticated_client.post(
        "/api/v1/lab/batches", json={"recipe_version_id": version, "label": "B", "og": "1.050"}
    ).json()
    detail = authenticated_client.get(f"/api/v1/lab/batches/{batch['id']}").json()
    assert {row["metric"] for row in detail["planned_vs_actual"]["rows"]} >= {"og", "fg"}
