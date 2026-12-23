"""Device readings for Lab batches. First adapter: the Tilt hydrometer.

The Tilt app (and TiltPi/TiltBridge) can post each reading to a "custom cloud
URL". A batch gets its own secret URL; whatever posts to it lands on that
batch. The device never logs in, so the token in the URL is the only key.
"""

from __future__ import annotations

import secrets
import uuid
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.errors import DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.domain.identity.models import User
from brewing_api.domain.lab.models import LabBatch, LabReading
from brewing_api.platform.time import utc_now

INGEST_PREFIX = "/api/v1/lab/ingest/tilt/"


def _owned_batch(db: Session, user: User, batch_id: uuid.UUID) -> LabBatch:
    batch = db.scalar(select(LabBatch).where(LabBatch.id == batch_id, LabBatch.owner_id == user.id))
    if batch is None:
        raise NotFoundError("Batch not found")
    return batch


def tilt_link(db: Session, user: User, batch_id: uuid.UUID, renew: bool = False) -> dict:
    """The batch's logging path, created on first use; renew=True revokes the old one."""
    batch = _owned_batch(db, user, batch_id)
    if batch.ingest_token is None or renew:
        batch.ingest_token = secrets.token_urlsafe(24)
        audit(db, user.id, "LAB_INGEST_LINK_SET", "LabBatch", batch.id)
        db.commit()
    return {"path": INGEST_PREFIX + batch.ingest_token}


def _number(value) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise DomainError(f"Not a number: {value!r}", 422) from exc


def _field(payload: dict, *names: str):
    lowered = {str(key).lower(): value for key, value in payload.items()}
    for name in names:
        if name in lowered:
            return lowered[name]
    return None


def parse_tilt(payload: dict, unit: str | None = None) -> dict:
    """Read the Tilt app / TiltBridge payload: SG, Temp (F unless told C), Color,
    Beer and Comment."""
    gravity = _number(_field(payload, "sg", "gravity"))
    if gravity is not None and gravity > 500:  # some senders post 1050 for 1.050
        gravity = gravity / 1000
    if gravity is not None and not Decimal("0.980") <= gravity <= Decimal("1.200"):
        raise DomainError(f"Gravity {gravity} is out of range", 422)
    temp = _number(_field(payload, "temp", "temperature"))
    temp_unit = (unit or _field(payload, "temp_unit", "unit") or "F").upper()
    temperature_c = None
    if temp is not None:
        temperature_c = temp if temp_unit.startswith("C") else (temp - 32) * 5 / 9
        temperature_c = temperature_c.quantize(Decimal("0.01"))
    if gravity is None and temperature_c is None:
        raise DomainError("No SG or Temp in the reading", 422)
    # Senders post as they read, so the arrival time is the reading time. Their
    # Timepoint is local spreadsheet time with an unknown offset, kept only in raw.
    taken_at = utc_now()
    color = _field(payload, "color")
    return {
        "gravity": gravity.quantize(Decimal("0.0001")) if gravity is not None else None,
        "temperature_c": temperature_c,
        "taken_at": taken_at,
        "device": f"Tilt {color}".strip() if color else "Tilt",
        "comment": (_field(payload, "comment") or None),
    }


def ingest_tilt(db: Session, token: str, payload: dict, unit: str | None = None) -> LabReading:
    batch = db.scalar(select(LabBatch).where(LabBatch.ingest_token == token))
    if batch is None:
        raise NotFoundError("Unknown logging link")
    parsed = parse_tilt(payload, unit)
    reading = LabReading(
        owner_id=batch.owner_id,
        batch_id=batch.id,
        source="tilt",
        raw={str(k): str(v)[:200] for k, v in list(payload.items())[:20]},
        **parsed,
    )
    db.add(reading)
    db.commit()
    return reading


def list_readings(db: Session, user: User, batch_id: uuid.UUID) -> list[LabReading]:
    _owned_batch(db, user, batch_id)
    return list(
        db.scalars(
            select(LabReading).where(LabReading.batch_id == batch_id).order_by(LabReading.taken_at)
        )
    )


def add_reading(db: Session, user: User, batch_id: uuid.UUID, command) -> LabReading:
    """A gravity and/or temperature the brewer took by hand, next to any Tilt ones."""
    batch = _owned_batch(db, user, batch_id)
    if command.gravity is None and command.temperature_c is None:
        raise DomainError("Enter a gravity or a temperature", 422)
    reading = LabReading(
        owner_id=user.id,
        batch_id=batch.id,
        source="manual",
        device="By hand",
        taken_at=utc_now(),
        raw={},
        **command.model_dump(),
    )
    db.add(reading)
    db.commit()
    return reading


def delete_reading(db: Session, user: User, batch_id: uuid.UUID, reading_id: uuid.UUID) -> None:
    """Remove a mistyped reading. Device readings stay as they were sent."""
    _owned_batch(db, user, batch_id)
    reading = db.get(LabReading, reading_id)
    if reading is None or reading.batch_id != batch_id or reading.source != "manual":
        raise NotFoundError("Reading not found")
    db.delete(reading)
    db.commit()
