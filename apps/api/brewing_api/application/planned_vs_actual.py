"""Planned vs actual for one Lab batch: the recipe's calculated numbers against
what was measured, with simple tolerance bands, and the brewhouse efficiency the
measurements imply (the number to put back into the equipment profile)."""

from __future__ import annotations

from decimal import Decimal

from brewing_api.domain.lab.models import LabBatch
from brewing_api.domain.recipes.models import RecipeVersion

# (ok band, warn band) as absolute differences; beyond warn reads "off".
GRAVITY_BANDS = (Decimal("0.003"), Decimal("0.006"))
ATTENUATION_BANDS = (Decimal("3"), Decimal("6"))  # percentage points
ABV_BANDS = (Decimal("0.3"), Decimal("0.6"))
VOLUME_BANDS = (Decimal("0.05"), Decimal("0.10"))  # fraction of planned


def _dec(value) -> Decimal | None:
    if value in (None, "", "None"):
        return None
    return Decimal(str(value))


def _status(difference: Decimal | None, bands: tuple[Decimal, Decimal]) -> str:
    if difference is None:
        return "missing"
    size = abs(difference)
    return "ok" if size <= bands[0] else "warn" if size <= bands[1] else "off"


def _row(metric: str, planned, actual, bands, *, relative: bool = False) -> dict:
    difference = None
    if planned is not None and actual is not None:
        difference = (actual - planned) / planned if relative else actual - planned
    return {
        "metric": metric,
        "planned": None if planned is None else str(planned),
        "actual": None if actual is None else str(actual),
        "difference": None if difference is None else str(difference),
        "status": _status(difference, bands) if planned is not None else "missing",
    }


def planned_vs_actual(version: RecipeVersion, batch: LabBatch) -> dict:
    outputs = version.calculation_outputs or {}
    planned_og = _dec(outputs.get("og"))
    planned_fg = _dec(outputs.get("fg_estimate"))
    planned_abv = _dec(outputs.get("abv_percent_estimate"))
    planned_volume = _dec(outputs.get("batch_liters")) or version.batch_size_liters
    share = getattr(batch, "wort_share", None)
    if planned_volume and share:
        planned_volume *= share
    planned_att = None
    if planned_og and planned_fg and planned_og > 1:
        planned_att = (planned_og - planned_fg) / (planned_og - 1) * 100

    og, fg, volume = batch.og, batch.fg, batch.fermenter_volume_liters
    att = abv = None
    if og and fg and og > 1 and fg < og:
        att = (og - fg) / (og - 1) * 100
        abv = (og - fg) * Decimal("131.25")

    # Pre-boil readings come from the brew-day checklist, when one was used.
    entries = (getattr(batch, "brew_day", None) or {}).get("entries", {})
    planned_pre_volume = _dec(outputs.get("pre_boil_liters"))
    planned_pre_gravity = None
    if planned_og and planned_pre_volume and _dec(outputs.get("post_boil_liters")):
        # Boiling drives off water, not sugar: same points in the pre-boil volume.
        kettle_loss = _dec((version.equipment_snapshot or {}).get("kettle_loss_liters")) or 0
        end_volume = _dec(outputs["post_boil_liters"]) + kettle_loss
        planned_pre_gravity = (1 + (planned_og - 1) * end_volume / planned_pre_volume).quantize(
            Decimal("0.0001")
        )

    rows = [
        _row(
            "preboil_gravity",
            planned_pre_gravity,
            _dec(entries.get("preboil_gravity")),
            GRAVITY_BANDS,
        ),
        _row(
            "preboil_volume_liters",
            planned_pre_volume,
            _dec(entries.get("preboil_volume_liters")),
            VOLUME_BANDS,
            relative=True,
        ),
        _row("og", planned_og, og, GRAVITY_BANDS),
        _row("fg", planned_fg, fg, GRAVITY_BANDS),
        _row("attenuation_percent", planned_att, att, ATTENUATION_BANDS),
        _row("abv_percent", planned_abv, abv, ABV_BANDS),
        _row("volume_liters", planned_volume, volume, VOLUME_BANDS, relative=True),
    ]

    # Extract scales with efficiency: same grain, more points x volume = more efficient.
    setting = _dec((version.equipment_snapshot or {}).get("brewhouse_efficiency"))
    efficiency = None
    if setting and planned_og and og and planned_og > 1 and og > 1 and planned_volume:
        measured_volume = volume or planned_volume
        implied = setting * ((og - 1) * measured_volume) / ((planned_og - 1) * planned_volume)
        efficiency = {
            "setting_percent": str(setting * 100),
            "implied_percent": str(implied * 100),
            "volume_assumed": volume is None,
            # Outside this the inputs are almost surely wrong (often the volume).
            "plausible": Decimal("0.30") <= implied <= Decimal("1.00"),
        }
    return {"rows": rows, "efficiency": efficiency}
