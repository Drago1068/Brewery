"""One brew day, two fermenters.

A split brew makes one wort and changes only what happens in the fermenter (yeast, dry hop,
temperature). It is stored as two batches. The first carries the brew day; the second points
at it with ``brewed_with_id`` and gets the shared part of the record copied over on each save,
so both always show the same OG, mash and boil. Each holds ``wort_share`` of the volume.
"""

from __future__ import annotations

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.domain.lab.models import LabBatch

# What goes in after the wort is divided.
FERMENTER_STAGES = ("DRY_HOP", "FERMENTATION", "PACKAGING")
# The parts of the brew-day record that belong to one fermenter.
OWN_STEPS = ("pitch", "later")
OWN_ENTRIES = ("fg", "fermenter_volume_liters", "pitch_temperature_c")


def in_fermenter(use_stage: str) -> bool:
    return use_stage in FERMENTER_STAGES


def share_of(batch: LabBatch) -> Decimal:
    return batch.wort_share or Decimal(1)


def _merged(shared: dict, own: dict, own_keys: tuple[str, ...]) -> dict:
    return {k: v for k, v in shared.items() if k not in own_keys} | {
        k: v for k, v in own.items() if k in own_keys
    }


def share_brew_day(db: Session, batch: LabBatch) -> None:
    """Copy the brew day to the batch that shares this wort. Call before committing."""
    if batch.wort_share is None:
        return
    for twin in db.scalars(select(LabBatch).where(LabBatch.brewed_with_id == batch.id)):
        twin.brew_date = batch.brew_date
        twin.og = batch.og
        source, own = batch.brew_day or {}, twin.brew_day or {}
        if source:
            twin.brew_day = {
                **own,
                "readings": source.get("readings", {}),
                "done": _merged(source.get("done", {}), own.get("done", {}), OWN_STEPS),
                "entries": _merged(source.get("entries", {}), own.get("entries", {}), OWN_ENTRIES),
            }


def split_view(db: Session, batch: LabBatch) -> dict | None:
    """For the brew-day screen: the other fermenter, and which of the two this is."""
    if batch.wort_share is None:
        return None
    other = (
        db.get(LabBatch, batch.brewed_with_id)
        if batch.brewed_with_id
        else db.scalar(select(LabBatch).where(LabBatch.brewed_with_id == batch.id))
    )
    if other is None:
        return None
    return {
        "second": batch.brewed_with_id is not None,
        "other_batch_id": other.id,
        "other_label": other.label,
    }
