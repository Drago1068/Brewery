"""QA tasting panels for a production brewery.

True-to-brand: each taster says whether the batch tastes like the brand (its recipe's
sensory target) and ticks any off-flavors; the batch passes when the true-to-brand share
reaches the panel's pass percentage and no off-flavor is flagged by a third of tasters.

Triangle: each seat gets three coded cups, two of one beer and one of the other, in one
of the six balanced orders; tasters pick the odd cup. The beers differ (95% confidence)
when the correct picks reach the binomial critical number for chance = 1/3.
"""

import secrets
import uuid
from datetime import date
from math import comb

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.errors import ConflictError, DomainError, NotFoundError
from brewing_api.application.events import audit
from brewing_api.domain.identity.models import User
from brewing_api.domain.lab.models import LabBatch, QaPanel, QaResponse, SensoryTarget
from brewing_api.domain.recipes.models import Recipe, RecipeVersion

TRIANGLE_ORDERS = ("AAB", "ABA", "BAA", "ABB", "BAB", "BBA")


def triangle_critical(tasters: int, alpha: float = 0.05) -> int | None:
    """Fewest correct picks out of `tasters` that chance (1/3) reaches with p <= alpha."""
    if tasters < 1:
        return None
    for k in range(tasters + 1):
        tail = sum(
            comb(tasters, i) * (1 / 3) ** i * (2 / 3) ** (tasters - i)
            for i in range(k, tasters + 1)
        )
        if tail <= alpha:
            return k
    return None


def triangle_seats(seats: int, rng: secrets.SystemRandom | None = None) -> list[dict]:
    """Seat plans: three unique 3-digit cup codes per seat and which sample to pour in each.
    Orders cycle through the six balanced orders so each appears equally often."""
    rng = rng or secrets.SystemRandom()
    used: set[str] = set()
    plans = []
    for seat in range(1, seats + 1):
        order = TRIANGLE_ORDERS[(seat - 1) % len(TRIANGLE_ORDERS)]
        cups = []
        for sample in order:
            code = f"{rng.randint(100, 999)}"
            while code in used:
                code = f"{rng.randint(100, 999)}"
            used.add(code)
            cups.append({"code": code, "sample": sample})
        odd = "B" if order.count("A") == 2 else "A"
        plans.append(
            {
                "seat": seat,
                "cups": cups,
                "odd_code": next(c["code"] for c in cups if c["sample"] == odd),
            }
        )
    return plans


def _owned_batch(db: Session, user: User, batch_id: uuid.UUID) -> LabBatch:
    batch = db.get(LabBatch, batch_id)
    if batch is None or batch.owner_id != user.id:
        raise NotFoundError("Batch not found")
    return batch


def _owned_panel(db: Session, user: User, panel_id: uuid.UUID) -> QaPanel:
    panel = db.get(QaPanel, panel_id)
    if panel is None or panel.owner_id != user.id:
        raise NotFoundError("QA panel not found")
    return panel


def _brand(db: Session, batch: LabBatch) -> dict:
    version = db.get(RecipeVersion, batch.recipe_version_id)
    recipe = db.get(Recipe, version.recipe_id) if version else None
    target = db.scalar(
        select(SensoryTarget).where(SensoryTarget.recipe_version_id == batch.recipe_version_id)
    )
    return {
        "recipe": recipe.name if recipe else None,
        "style": version.style_name if version else None,
        "target": None
        if target is None
        else {
            "summary": target.summary,
            "aroma": target.aroma,
            "appearance": target.appearance,
            "flavor": target.flavor,
            "mouthfeel": target.mouthfeel,
            "descriptors": target.descriptors or [],
        },
    }


def create_panel(db: Session, user: User, batch_id: uuid.UUID, command) -> dict:
    batch = _owned_batch(db, user, batch_id)
    setup: dict = {}
    if command.kind == "triangle":
        reference = None
        if command.compare_batch_id:
            other = _owned_batch(db, user, command.compare_batch_id)
            if other.id == batch.id:
                raise DomainError("Compare the batch with a different beer.")
            reference = other.label
        reference = (command.compare_label or "").strip() or reference
        if not reference:
            raise DomainError("Name the beer to compare with (another batch or a reference).")
        setup = {
            "sample_a": batch.label,
            "sample_b": reference[:160],
            "compare_batch_id": str(command.compare_batch_id) if command.compare_batch_id else None,
            "seats": triangle_seats(command.seats),
        }
    title = (command.title or "").strip() or (
        f"True to brand: {batch.label}"
        if command.kind == "true_to_brand"
        else f"Triangle: {batch.label} vs {setup['sample_b']}"
    )
    panel = QaPanel(
        owner_id=user.id,
        batch_id=batch.id,
        kind=command.kind,
        title=title[:160],
        held_on=command.held_on or date.today(),
        pass_percent=command.pass_percent,
        setup=setup,
        notes=command.notes,
    )
    db.add(panel)
    db.flush()
    audit(db, user.id, "QA_PANEL_CREATED", "QaPanel", panel.id, {"kind": panel.kind})
    db.commit()
    return panel_detail(db, user, panel.id)


def add_response(db: Session, user: User, panel_id: uuid.UUID, command) -> dict:
    panel = _owned_panel(db, user, panel_id)
    if panel.status != "open":
        raise ConflictError("This panel is closed. Reopen it to add answers.")
    response = QaResponse(
        owner_id=user.id,
        panel_id=panel.id,
        taster=command.taster.strip()[:120],
        off_flavors=sorted(set(command.off_flavors)),
        comment=(command.comment or "").strip() or None,
    )
    if panel.kind == "true_to_brand":
        if command.true_to_brand is None:
            raise DomainError("Say whether the beer is true to brand.")
        response.true_to_brand = command.true_to_brand
    else:
        seats = {plan["seat"]: plan for plan in panel.setup.get("seats", [])}
        plan = seats.get(command.seat or 0)
        if plan is None:
            raise DomainError(f"Pick a seat from 1 to {len(seats)}.")
        codes = [cup["code"] for cup in plan["cups"]]
        if command.picked_code not in codes:
            raise DomainError(f"Pick one of the cups at seat {plan['seat']}: {', '.join(codes)}.")
        taken = db.scalar(
            select(QaResponse.id).where(
                QaResponse.panel_id == panel.id, QaResponse.seat == plan["seat"]
            )
        )
        if taken:
            raise ConflictError(f"Seat {plan['seat']} already answered.")
        response.seat = plan["seat"]
        response.picked_code = command.picked_code
        response.correct = command.picked_code == plan["odd_code"]
        response.preference = command.preference
    db.add(response)
    db.commit()
    return panel_detail(db, user, panel.id)


def update_panel(db: Session, user: User, panel_id: uuid.UUID, command) -> dict:
    panel = _owned_panel(db, user, panel_id)
    for field in ("status", "notes", "pass_percent", "title"):
        if field in command.model_fields_set and getattr(command, field) is not None:
            setattr(panel, field, getattr(command, field))
    db.commit()
    return panel_detail(db, user, panel.id)


def delete_panel(db: Session, user: User, panel_id: uuid.UUID) -> None:
    panel = _owned_panel(db, user, panel_id)
    audit(db, user.id, "QA_PANEL_DELETED", "QaPanel", panel.id, {"title": panel.title})
    db.delete(panel)
    db.commit()


def _responses(db: Session, panel_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[QaResponse]]:
    rows: dict[uuid.UUID, list[QaResponse]] = {pid: [] for pid in panel_ids}
    if not panel_ids:
        return rows
    for row in db.scalars(
        select(QaResponse).where(QaResponse.panel_id.in_(panel_ids)).order_by(QaResponse.created_at)
    ):
        rows[row.panel_id].append(row)
    return rows


def summarize(panel: QaPanel, responses: list[QaResponse]) -> dict:
    count = len(responses)
    off: dict[str, int] = {}
    for response in responses:
        for flavor in response.off_flavors or []:
            off[flavor] = off.get(flavor, 0) + 1
    flagged = sorted((f for f, n in off.items() if count and n * 3 >= count), key=lambda f: -off[f])
    summary: dict = {
        "responses": count,
        "off_flavors": dict(sorted(off.items(), key=lambda item: -item[1])),
        "flagged_off_flavors": flagged,
    }
    if panel.kind == "true_to_brand":
        yes = sum(1 for r in responses if r.true_to_brand)
        percent = round(yes * 100 / count) if count else None
        summary.update({"true_to_brand": yes, "percent": percent})
        if count == 0:
            summary.update({"result": "waiting", "message": "No answers yet."})
        elif percent >= panel.pass_percent and not flagged:
            summary.update(
                {
                    "result": "pass",
                    "message": f"{percent}% true to brand (pass at {panel.pass_percent}%).",
                }
            )
        else:
            reasons = []
            if percent < panel.pass_percent:
                reasons.append(f"{percent}% true to brand, below {panel.pass_percent}%")
            if flagged:
                reasons.append("off-flavor flagged by a third or more: " + ", ".join(flagged))
            summary.update({"result": "fail", "message": "; ".join(reasons).capitalize() + "."})
    else:
        correct = sum(1 for r in responses if r.correct)
        needed = triangle_critical(count)
        summary.update(
            {"correct": correct, "needed": needed, "preferred": preferences(panel, responses)}
        )
        if count == 0:
            summary.update({"result": "waiting", "message": "No answers yet."})
        elif needed is None:
            summary.update(
                {
                    "result": "too_few",
                    "message": f"{correct} of {count} picked the odd cup. A triangle test needs "
                    "at least 3 tasters to show a difference.",
                }
            )
        elif correct >= needed:
            summary.update(
                {
                    "result": "different",
                    "message": f"{correct} of {count} picked the odd cup (needed {needed}): "
                    "the beers taste different (95% confidence).",
                }
            )
        else:
            summary.update(
                {
                    "result": "same",
                    "message": f"{correct} of {count} picked the odd cup (needed {needed}): "
                    "no detectable difference.",
                }
            )
    return summary


def preferences(panel: QaPanel, responses: list[QaResponse]) -> dict[str, int]:
    """Which beer the tasters who found the odd cup liked better. The others could not
    tell the beers apart, so their preference says nothing about them."""
    votes = {"A": 0, "B": 0, "none": 0}
    samples = {
        cup["code"]: cup["sample"]
        for plan in (panel.setup or {}).get("seats", [])
        for cup in plan["cups"]
    }
    for response in responses:
        if not response.correct or response.preference is None:
            continue
        odd = samples[response.picked_code]
        if response.preference == "none":
            votes["none"] += 1
        else:
            votes[odd if response.preference == "odd" else ("B" if odd == "A" else "A")] += 1
    return votes


def triangle_odds(tasters: int, share: float = 0.5) -> dict:
    """How many must pick the odd cup, and how likely the test is to show a difference
    that `share` of people can really taste (the rest guess right one time in three)."""
    needed = triangle_critical(tasters)
    p = share + (1 - share) / 3
    chance = (
        0.0
        if needed is None
        else sum(
            comb(tasters, k) * p**k * (1 - p) ** (tasters - k) for k in range(needed, tasters + 1)
        )
    )
    return {"tasters": tasters, "needed": needed, "chance_percent": round(chance * 100)}


def _panel_view(db: Session, panel: QaPanel, responses: list[QaResponse], full: bool) -> dict:
    batch = db.get(LabBatch, panel.batch_id)
    view = {
        "id": panel.id,
        "batch_id": panel.batch_id,
        "batch_label": batch.label if batch else None,
        "kind": panel.kind,
        "title": panel.title,
        "held_on": panel.held_on,
        "status": panel.status,
        "pass_percent": panel.pass_percent,
        "notes": panel.notes,
        "created_at": panel.created_at,
        "summary": summarize(panel, responses),
    }
    if full:
        setup = dict(panel.setup or {})
        answered = {r.seat for r in responses if r.seat}
        if setup.get("seats"):
            setup["seats"] = [
                {**plan, "answered": plan["seat"] in answered} for plan in setup["seats"]
            ]
        view["setup"] = setup
        view["brand"] = _brand(db, batch) if batch else None
        view["responses"] = [
            {
                "id": r.id,
                "taster": r.taster,
                "seat": r.seat,
                "true_to_brand": r.true_to_brand,
                "picked_code": r.picked_code,
                "correct": r.correct,
                "preference": r.preference,
                "off_flavors": r.off_flavors or [],
                "comment": r.comment,
                "created_at": r.created_at,
            }
            for r in responses
        ]
    return view


def panel_detail(db: Session, user: User, panel_id: uuid.UUID) -> dict:
    panel = _owned_panel(db, user, panel_id)
    return _panel_view(db, panel, _responses(db, [panel.id])[panel.id], full=True)


def list_panels(db: Session, user: User, batch_id: uuid.UUID | None = None) -> list[dict]:
    query = select(QaPanel).where(QaPanel.owner_id == user.id)
    if batch_id:
        query = query.where(QaPanel.batch_id == batch_id)
    panels = list(db.scalars(query.order_by(QaPanel.held_on.desc(), QaPanel.created_at.desc())))
    responses = _responses(db, [p.id for p in panels])
    return [_panel_view(db, p, responses[p.id], full=False) for p in panels]
