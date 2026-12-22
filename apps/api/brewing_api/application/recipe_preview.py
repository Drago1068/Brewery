"""Live numbers for the recipe editor (BeerSmith style): OG, FG, ABV, IBU, color and
per-line grist % and IBU, computed with the same code that saves a version, without saving."""

from decimal import Decimal
from types import SimpleNamespace

from calculations import fermentable_gravity_points
from sqlalchemy.orm import Session

from brewing_api.application.brewing_core import (
    _calculate,
    _ingredient_and_unit,
    _owned,
    hop_line_ibu,
)
from brewing_api.application.errors import DomainError
from brewing_api.application.recipe_actions import (
    DEFAULT_ATTENUATION,
    DEFAULT_CARBONATION,
    DEFAULT_GRAIN_C,
    DEFAULT_MASH_C,
    DEFAULT_MASH_RATIO,
)
from brewing_api.application.recipe_checks import _style
from brewing_api.application.recipes import get_owned_version
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User

BITTERING_USES = {"BOIL", "FIRST_WORT", "WHIRLPOOL"}


def _text(value) -> str | None:
    return None if value is None else str(value)


def _style_view(db: Session, user: User, style_name: str | None, source_record) -> dict | None:
    style = _style(db, user, SimpleNamespace(style_name=style_name, source_record=source_record))
    if style is None:
        return None
    return {
        "name": style.name,
        "guide": style.guide,
        "code": style.code,
        "source": getattr(style, "source", "imported"),
        "ranges": {
            prefix: [_text(getattr(style, f"{prefix}_min")), _text(getattr(style, f"{prefix}_max"))]
            for prefix in ("og", "fg", "abv", "ibu", "srm")
        },
    }


def preview(db: Session, user: User, command) -> dict:
    equipment = _owned(
        db, EquipmentProfile, user.id, command.equipment_profile_id, "Equipment profile"
    )
    inputs: dict = {}
    source_record = None
    if command.source_version_id:
        source = get_owned_version(db, user, command.source_version_id)
        inputs = source.calculation_inputs or {}
        source_record = source.source_record

    def assumed(key: str, default: Decimal) -> Decimal:
        return Decimal(str(inputs[key])) if inputs.get(key) is not None else default

    resolved = [
        (line, _ingredient_and_unit(db, user, line.ingredient_id, line.unit), None)
        for line in command.ingredients
    ]
    style = _style_view(db, user, command.style_name, source_record)
    batch = command.batch_size_liters
    try:
        _inputs, outputs = _calculate(
            resolved,
            equipment,
            batch,
            command.boil_duration_minutes,
            command.apparent_attenuation or DEFAULT_ATTENUATION,
            assumed("mash_ratio_liters_per_kg", DEFAULT_MASH_RATIO),
            assumed("grain_temperature_c", DEFAULT_GRAIN_C),
            assumed("mash_temperature_c", DEFAULT_MASH_C),
            command.carbonation_volumes or DEFAULT_CARBONATION,
        )
    except DomainError as error:
        return {"outputs": None, "lines": [], "style": style, "message": str(error)}
    except (KeyError, ValueError, ArithmeticError) as error:
        return {
            "outputs": None,
            "lines": [],
            "style": style,
            "message": f"Can't calculate yet: {error}",
        }

    og = Decimal(outputs["og"])
    grist_grams = sum(
        (line.amount for line, item, _lot in resolved if item.category == "FERMENTABLE"),
        Decimal("0"),
    )
    lines = []
    for line, item, lot in resolved:
        row: dict = {"percent": None, "gravity_points": None, "ibu": None}
        if item.category == "FERMENTABLE":
            row["percent"] = _text((line.amount * 100 / grist_grams).quantize(Decimal("0.1")))
            points = fermentable_gravity_points(
                Decimal(str(item.attributes["potential_ppg"])),
                line.amount,
                batch,
                equipment.brewhouse_efficiency,
            )
            row["gravity_points"] = _text(points.quantize(Decimal("0.1")))
        elif item.category == "HOP" and line.use_stage in BITTERING_USES:
            row["ibu"] = _text(
                hop_line_ibu(line, item, lot, og, batch, equipment).quantize(Decimal("0.1"))
            )
        lines.append(row)
    points = (og - 1) * 1000
    ibu = Decimal(outputs["ibu_estimate"])
    outputs["bu_gu"] = _text((ibu / points).quantize(Decimal("0.01"))) if points > 0 else None
    return {"outputs": outputs, "lines": lines, "style": style, "message": None}
