"""Move an open guided brew session (the old brew screen) to a Lab batch, so a
brew in progress continues on the brew-day screen with its readings, notes,
finished stages and mash timer. The old session is closed, not deleted."""

from __future__ import annotations

import copy
import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.brew_day import get_session
from brewing_api.application.brew_day_checklist import (
    BATCH_COLUMNS,
    ENTRIES,
    _mash_average,
    _progress,
    _steps,
    main_rest_key,
)
from brewing_api.application.errors import ConflictError
from brewing_api.application.phase3.commands import abort_session
from brewing_api.application.phase4.derived_gravity import effective_measurement_leaf
from brewing_api.application.phase4.notes import list_session_notes
from brewing_api.application.phase4.sessions import get_fermentation_session
from brewing_api.application.phase4.transitions import SessionCommand, abort_fermentation_session
from brewing_api.domain.brew_day.models import BrewNote
from brewing_api.domain.brew_sessions.models import BrewSession, BrewStage, BrewTimer
from brewing_api.domain.fermentation.models import (
    FermentationMeasurement,
    FermentationYeastPitchReference,
)
from brewing_api.domain.identity.models import User
from brewing_api.domain.lab.models import LabBatch, LabReading
from brewing_api.domain.measurements.models import Measurement
from brewing_api.platform.time import utc_now

ENTRY_FOR = {
    "MASH_PH": "mash_ph",
    "MASH_GRAVITY": "mash_gravity",
    "POST_MASH_GRAVITY": "mash_gravity",
    "PRE_BOIL_GRAVITY": "preboil_gravity",
    "PRE_BOIL_VOLUME": "preboil_volume_liters",
    "ORIGINAL_GRAVITY": "og",
    "KNOCKOUT_VOLUME": "fermenter_volume_liters",
    "PITCH_TEMPERATURE": "pitch_temperature_c",
}
MASH_TEMPERATURES = ("MASH_IN_TEMPERATURE", "MASH_REST_TEMPERATURE")
STEP_FOR = {
    "WATER_PREPARATION": "strike-water",
    "MASH_IN": "mash-in",
    "LAUTER_SPARGE": "lauter",
    "BOIL": "boil-start",
    "TRANSFER": "chill",
    "YEAST_PITCH": "pitch",
}


def _copy_brew(db: Session, user: User, session: BrewSession) -> LabBatch:
    """A new batch with everything the guided session recorded. Not committed."""
    started = session.started_at or utc_now()
    batch = LabBatch(
        owner_id=user.id,
        recipe_version_id=session.recipe_version_id,
        label=f"Brew {started:%Y-%m-%d}",
        brew_date=started.date(),
    )
    db.add(batch)
    db.flush()
    steps = _steps(db, batch)
    rest = main_rest_key(steps)
    record = _progress(batch)

    # Oldest first, so a correction replaces the reading it corrects.
    for item in db.scalars(
        select(Measurement)
        .where(Measurement.brew_session_id == session.id)
        .order_by(Measurement.created_at)
    ):
        if item.measurement_type in MASH_TEMPERATURES:
            record["readings"][str(item.correction_of_id or item.id)] = {
                "step": rest,
                "at": item.measured_at.isoformat(),
                "temperature_c": str(item.value),
            }
            continue
        key = ENTRY_FOR.get(item.measurement_type)
        if key and ENTRIES[key][0] <= item.value <= ENTRIES[key][1]:
            record["entries"][key] = str(item.value)
            if key in BATCH_COLUMNS:
                setattr(batch, BATCH_COLUMNS[key], Decimal(item.value))
    if record["readings"]:
        _mash_average(record, rest)

    for note in db.scalars(select(BrewNote).where(BrewNote.brew_session_id == session.id)):
        record["notes"][str(note.id)] = {
            "at": note.created_at.isoformat(),
            "text": note.body[:2000],
        }

    for stage in db.scalars(select(BrewStage).where(BrewStage.brew_session_id == session.id)):
        kind = stage.canonical_stage_type or stage.name
        if stage.status == "COMPLETED":
            when = (stage.completed_at or utc_now()).isoformat()
            if kind == "MASH":
                keys = [s["key"] for s in steps if s["key"].startswith("mash-rest-")]
                keys.append("mash-in")
            else:
                keys = [STEP_FOR[kind]] if kind in STEP_FOR else []
            record["done"].update(dict.fromkeys(keys, when))
        elif kind == "MASH" and stage.status in {"ACTIVE", "PAUSED"}:
            record["done"]["mash-in"] = (stage.started_at or started).isoformat()
            timer = db.scalar(
                select(BrewTimer)
                .where(BrewTimer.brew_stage_id == stage.id)
                .where(BrewTimer.timer_type == "STAGE_PRIMARY")
            )
            if timer and timer.status in {"RUNNING", "PAUSED", "EXPIRED"}:
                start = timer.started_at + timedelta(seconds=timer.accumulated_pause_seconds)
                record["timers"]["mash-rest-0"] = start.isoformat()
                if timer.paused_at:
                    record["paused"]["mash-rest-0"] = timer.paused_at.isoformat()
    batch.brew_day = record
    return batch


def move_session(db: Session, user: User, session_id: uuid.UUID) -> uuid.UUID:
    session = get_session(db, user, session_id)
    if session.status not in {"ACTIVE", "PAUSED"}:
        raise ConflictError("Only an open brew session can be moved")
    batch_id = _copy_brew(db, user, session).id
    # Commits the batch and closes the old session together.
    abort_session(
        db,
        user,
        session_id,
        "Moved to the brew-day screen",
        session.revision,
        uuid.uuid4().hex,
    )
    return batch_id


def move_fermentation(db: Session, user: User, session_id: uuid.UUID) -> uuid.UUID:
    """The same for an open worksheet on the old fermentation screen: its brew day, pitch
    time, gravity and temperature readings and notes."""
    session = get_fermentation_session(db, user, session_id)
    batch = _copy_brew(db, user, db.get(BrewSession, session.brew_session_id))
    record = copy.deepcopy(batch.brew_day)
    pitch = db.scalar(
        select(FermentationYeastPitchReference).where(
            FermentationYeastPitchReference.fermentation_session_id == session.id
        )
    )
    when = pitch.pitched_at if pitch else session.started_at or utc_now()
    record["done"]["pitch"] = when.isoformat()
    for note in list_session_notes(db, session.id):
        record["notes"][str(note.id)] = {
            "at": note.created_at.isoformat(),
            "text": note.body[:2000],
        }
    batch.brew_day = record

    columns = {
        "FERMENTATION_GRAVITY": "gravity",
        "FERMENTATION_TEMPERATURE": "temperature_c",
        "CONDITIONING_TEMPERATURE": "temperature_c",
    }
    for item in db.scalars(
        select(FermentationMeasurement)
        .where(FermentationMeasurement.fermentation_session_id == session.id)
        .order_by(FermentationMeasurement.observed_at)
    ):
        if item.measurement_type not in columns:
            continue
        _, correction = effective_measurement_leaf(db, item)
        db.add(
            LabReading(
                owner_id=user.id,
                batch_id=batch.id,
                source="manual",
                device="By hand",
                taken_at=(correction or item).observed_at or item.observed_at,
                comment=item.note,
                raw={},
                **{columns[item.measurement_type]: (correction or item).canonical_value},
            )
        )
    batch_id = batch.id
    # Commits the batch and closes the old worksheet together.
    abort_fermentation_session(
        db,
        user,
        session_id,
        SessionCommand(
            operation_id=uuid.uuid4().hex,
            expected_revision=session.revision,
            reason="Moved to the Fermentation screen",
        ),
    )
    return batch_id
