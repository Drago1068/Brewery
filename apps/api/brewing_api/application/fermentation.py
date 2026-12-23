"""The Fermentation menu: which batches are in a fermenter, their log and forecast."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, time, timedelta
from statistics import median

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.errors import ConflictError
from brewing_api.application.events import audit
from brewing_api.application.fermentation_forecast import Expected, Forecast, forecast
from brewing_api.application.lab import _owned_batch
from brewing_api.application.lab_readings import set_fermenter
from brewing_api.domain.fermentation.models import FermentationSession
from brewing_api.domain.identity.models import User
from brewing_api.domain.lab.models import LabBatch, LabReading
from brewing_api.domain.recipes.models import Recipe, RecipeProcessDetail, RecipeVersion
from brewing_api.platform.time import utc_now

DEFAULT_DAYS = 7
HISTORY = 5  # earlier batches of the recipe to learn from
TILT_QUIET = timedelta(hours=6)
MANUAL_QUIET = timedelta(days=4)
TEMPERATURE_BAND_C = 2.23  # 4 F, the "off" band on the brew-day screen


def aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def points_of(gravity) -> float:
    return (float(gravity) - 1) * 1000


def sg_of(points: float | None) -> str | None:
    return None if points is None else f"{1 + points / 1000:.4f}"


def pitched_at(batch: LabBatch, readings: list) -> datetime | None:
    """When the yeast went in: ticked on brew day, else the brew date or first reading."""
    ticked = ((batch.brew_day or {}).get("done") or {}).get("pitch")
    if ticked:
        return aware(datetime.fromisoformat(ticked))
    first = aware(readings[0].taken_at) if readings else None
    brewed = datetime.combine(batch.brew_date, time(12), UTC) if batch.brew_date else None
    return min(first, brewed) if first and brewed else first or brewed


def stage(batch: LabBatch, has_readings: bool) -> str:
    if batch.packaged_on:
        return "packaged"
    if batch.fg is not None:
        return "finished"
    pitched = ((batch.brew_day or {}).get("done") or {}).get("pitch")
    return "fermenting" if pitched or has_readings else "brewing"


def stages(db: Session, batches: list[LabBatch]) -> dict[uuid.UUID, str]:
    ids = [batch.id for batch in batches if not batch.packaged_on]
    logged = (
        set(db.scalars(select(LabReading.batch_id).where(LabReading.batch_id.in_(ids)).distinct()))
        if ids
        else set()
    )
    return {batch.id: stage(batch, batch.id in logged) for batch in batches}


def _readings(db: Session, batch_id: uuid.UUID) -> list[LabReading]:
    return list(
        db.scalars(
            select(LabReading).where(LabReading.batch_id == batch_id).order_by(LabReading.taken_at)
        )
    )


def gravity_series(readings: list, start: datetime) -> tuple[list[tuple[float, float]], float]:
    """Gravity points by hour since pitch, and how far the Tilt was off.

    A floating Tilt and a bench meter rarely agree. Where a hand reading was taken within
    three hours of a Tilt one, the Tilt is shifted to match the meter. Without such a pair
    the two are never mixed, because the gap between them would look like fermentation.
    """

    def hours(reading) -> float:
        return (aware(reading.taken_at) - start) / timedelta(hours=1)

    taken = [r for r in readings if r.gravity is not None]
    manual = [(hours(r), points_of(r.gravity)) for r in taken if r.source == "manual"]
    device = [(hours(r), points_of(r.gravity)) for r in taken if r.source != "manual"]
    if not manual or not device:
        return manual or device, 0.0
    gaps = []
    for t, g in manual:
        near = [d for u, d in device if abs(u - t) <= 3]
        if near:
            gaps.append(g - median(near))
    if gaps:
        offset = median(gaps)
        return sorted([*manual, *((t, g + offset) for t, g in device)]), offset
    return (manual if manual[-1][0] > device[-1][0] else device), 0.0


def _schedule(steps: list[dict], day: float) -> dict | None:
    """The recipe's fermentation step for this day, with its target temperature."""
    start = 0.0
    for step in steps:
        days = float(step.get("days") or 0)
        if days and day < start + days:
            low = float(step["temperature_c"])
            high = step.get("end_temperature_c")
            high = low if high in (None, "") else float(high)
            return {
                "name": step["name"],
                "temperature_c": round(low + (high - low) * (day - start) / days, 2),
            }
        start += days
    return None


def _history(db: Session, batch: LabBatch, recipe_id: uuid.UUID) -> list[tuple[float, float]]:
    """(attenuation, hours to final gravity or 0 if not logged) of this recipe's last batches."""
    earlier = db.scalars(
        select(LabBatch)
        .join(RecipeVersion, RecipeVersion.id == LabBatch.recipe_version_id)
        .where(
            RecipeVersion.recipe_id == recipe_id,
            LabBatch.owner_id == batch.owner_id,
            LabBatch.id != batch.id,
            LabBatch.og.is_not(None),
            LabBatch.fg.is_not(None),
        )
        .order_by(LabBatch.brew_date.desc(), LabBatch.created_at.desc())
        .limit(HISTORY)
    )
    out = []
    for old in earlier:
        og, fg = points_of(old.og), points_of(old.fg)
        if not og > fg or og <= 0:
            continue
        readings = _readings(db, old.id)
        start = pitched_at(old, readings)
        points = gravity_series(readings, start)[0] if start else []
        settled = next((t for t, g in points if g <= points[-1][1] + 1), 0.0) if points else 0.0
        # One late reading says when it was measured, not when it finished.
        out.append(((og - fg) / og, settled if len(points) >= 4 and settled > 24 else 0.0))
    return out


def _expected(db: Session, batch: LabBatch, version: RecipeVersion, steps: list[dict]):
    outputs = version.calculation_outputs or {}
    planned_og = points_of(outputs["og"]) if outputs.get("og") else 50.0
    planned_fg = points_of(outputs["fg_estimate"]) if outputs.get("fg_estimate") else 12.0
    og = points_of(batch.og) if batch.og else planned_og
    attenuation = (planned_og - planned_fg) / planned_og if planned_og > planned_fg > -10 else 0.75
    primary = float(steps[0].get("days") or 0) if steps else 0
    hours = (primary or DEFAULT_DAYS) * 24
    history = _history(db, batch, version.recipe_id)
    durations = [h for _, h in history if h]
    if history:
        attenuation = median(a for a, _ in history)
    if durations:
        hours = median(durations)
    return (
        Expected(
            og=og,
            fg=og * (1 - attenuation),
            fg_sd=2.5 if history else 4.0,
            hours=hours,
            hours_sd=max(24.0, hours * (0.3 if durations else 0.6)),
        ),
        len(history),
    )


def _status(result: Forecast, batch: LabBatch) -> str:
    return "finished" if batch.fg is not None else result.status


def summarize(db: Session, batch: LabBatch, readings: list[LabReading]) -> dict:
    version = db.get(RecipeVersion, batch.recipe_version_id)
    recipe = db.get(Recipe, version.recipe_id)
    detail = db.scalar(
        select(RecipeProcessDetail).where(RecipeProcessDetail.recipe_version_id == version.id)
    )
    steps = ((detail.fermentation if detail else None) or {}).get("steps") or []
    now = utc_now()
    start = pitched_at(batch, readings)
    expected, history = _expected(db, batch, version, steps)
    points, offset = gravity_series(readings, start) if start else ([], 0.0)

    def hours(moment: datetime) -> float:
        return (aware(moment) - start) / timedelta(hours=1)

    temperatures = [
        (hours(r.taken_at), float(r.temperature_c)) for r in readings if r.temperature_c is not None
    ]
    elapsed = hours(now) if start else 0.0
    result = forecast(points, expected, temperatures)
    status = _status(result, batch)
    warnings = [] if status == "finished" else list(result.warnings)
    latest = readings[-1] if readings else None
    measured = next((r for r in reversed(readings) if r.gravity is not None), None)
    current = _schedule(steps, elapsed / 24) if start else None
    if status != "finished" and latest is not None:
        quiet = TILT_QUIET if latest.source == "tilt" else MANUAL_QUIET
        if now - aware(latest.taken_at) > quiet:
            warnings.append("tilt_quiet" if latest.source == "tilt" else "reading_due")
        elif current and temperatures:
            difference = temperatures[-1][1] - current["temperature_c"]
            if abs(difference) > TEMPERATURE_BAND_C:
                warnings.append("too_warm" if difference > 0 else "too_cold")

    def at(hour: float | None) -> datetime | None:
        return None if hour is None or start is None else start + timedelta(hours=hour)

    show = status == "fermenting"
    return {
        "id": batch.id,
        "label": batch.label,
        "recipe_name": recipe.name,
        "version_number": version.version_number,
        "recipe_version_id": version.id,
        "fermenter": batch.fermenter,
        "fermenter_volume_liters": batch.fermenter_volume_liters,
        "stage": stage(batch, bool(readings)),
        "status": status,
        "warnings": warnings,
        "pitched_at": start,
        "days": None if start is None else round(max(elapsed, 0) / 24, 1),
        "og": batch.og,
        "fg": batch.fg,
        # Matches the chart and forecast: a Tilt number is shifted to agree with the meter.
        "gravity": None
        if measured is None
        else measured.gravity
        if measured.source == "manual"
        else sg_of(points_of(measured.gravity) + offset),
        "temperature_c": next(
            (r.temperature_c for r in reversed(readings) if r.temperature_c is not None), None
        ),
        "drop_24h": None if result.drop_24h is None else round(result.drop_24h, 1),
        "last_reading_at": aware(latest.taken_at) if latest else None,
        "last_source": latest.source if latest else None,
        "schedule": current,
        "expected_fg": sg_of(result.fg if show and result.fg is not None else expected.fg),
        "expected_days": round(expected.hours / 24, 1),
        "history_batches": history,
        "tilt_offset_points": round(offset, 1),
        "finish_at": at(result.finish_hours) if show else None,
        "finish_early": at(result.early_hours) if show else None,
        "finish_late": at(result.late_hours) if show else None,
        "curve": [{"at": at(t), "gravity": sg_of(g)} for t, g in result.curve] if show else [],
    }


def overview(db: Session, user: User) -> dict:
    """Batches in a fermenter, those waiting to go in, and old worksheets still open."""
    batches = list(
        db.scalars(
            select(LabBatch)
            .where(LabBatch.owner_id == user.id, LabBatch.packaged_on.is_(None))
            .order_by(LabBatch.brew_date.desc(), LabBatch.created_at.desc())
        )
    )
    at = stages(db, batches)
    rows = []
    for batch in batches:
        if at[batch.id] != "brewing":
            row = summarize(db, batch, _readings(db, batch.id))
            row.pop("curve")
            rows.append(row)
    rows.sort(key=lambda row: (row["stage"] == "finished", (row["fermenter"] or "~").lower()))
    names = {
        version_id: name
        for version_id, name in db.execute(
            select(RecipeVersion.id, Recipe.name)
            .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
            .where(RecipeVersion.id.in_({b.recipe_version_id for b in batches}))
        )
    }
    old = db.scalars(
        select(FermentationSession)
        .where(
            FermentationSession.user_id == user.id,
            FermentationSession.status.not_in(["CLOSED", "ABORTED"]),
        )
        .order_by(FermentationSession.started_at)
    )
    return {
        "batches": rows,
        "waiting": [
            {"id": b.id, "label": b.label, "recipe_name": names.get(b.recipe_version_id)}
            for b in batches
            if at[b.id] == "brewing"
        ],
        "old_sessions": [{"id": s.id, "started_at": s.started_at} for s in old],
    }


def detail(db: Session, user: User, batch_id: uuid.UUID) -> dict:
    batch = _owned_batch(db, user, batch_id)
    readings = _readings(db, batch.id)
    return {**summarize(db, batch, readings), "readings": readings}


def start(db: Session, user: User, batch_id: uuid.UUID, command) -> dict:
    """Put a batch in a fermenter: the pitch time (the same tick as on brew day)."""
    batch = _owned_batch(db, user, batch_id)
    if batch.packaged_on:
        raise ConflictError("This batch is already packaged.", "BATCH_PACKAGED")
    record = dict(batch.brew_day or {})
    when = aware(command.pitched_at or utc_now())
    record["done"] = {**(record.get("done") or {}), "pitch": when.isoformat()}
    batch.brew_day = record
    if command.fermenter:
        set_fermenter(db, batch, command.fermenter)
    audit(db, user.id, "FERMENTATION_STARTED", "LabBatch", batch.id)
    db.commit()
    return detail(db, user, batch_id)
