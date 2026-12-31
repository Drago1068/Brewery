"""Rule checks for a recipe version: style ranges and common process pitfalls.

Deterministic and explainable. Each finding says what was checked, the value,
the expected range and what to consider; the AI review builds on these rather
than replacing them.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.brewing_core import get_owned_version
from brewing_api.application.errors import ValidationConflictError
from brewing_api.application.style_library import BuiltInStyle, find_style
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.recipes.models import RecipeIngredient, RecipeVersion
from brewing_api.domain.styles.models import StyleGuideline

# (output key, style range, label, places, advice when low, advice when high)
STYLE_METRICS = (
    ("og", "og", "OG", 3, "add base malt or raise efficiency", "cut base malt"),
    (
        "fg_estimate",
        "fg",
        "FG",
        3,
        "mash higher or pick a less attenuative yeast",
        "mash lower or pick a more attenuative yeast",
    ),
    ("abv_percent_estimate", "abv", "ABV", 1, "raise OG", "lower OG"),
    (
        "ibu_estimate",
        "ibu",
        "IBU",
        0,
        "add bittering or hot-side hops",
        "trim bittering or whirlpool hops",
    ),
    (
        "color_srm_estimate",
        "srm",
        "Color (SRM)",
        1,
        "add a little darker malt",
        "reduce dark or crystal malt",
    ),
)
MASH_PH = (Decimal("5.2"), Decimal("5.6"))


def _style(db: Session, user: User, version: RecipeVersion) -> StyleGuideline | BuiltInStyle | None:
    """The brewer's own imported style ranges first, else the built-in BJCP ranges."""
    if not version.style_name:
        return None
    wanted = (version.source_record or {}).get("style_guide")
    candidates = list(
        db.scalars(
            select(StyleGuideline).where(
                StyleGuideline.owner_id == user.id, StyleGuideline.name == version.style_name
            )
        )
    )
    if not candidates:
        return find_style(version.style_name, wanted)
    for style in candidates:
        if style.guide == wanted:
            return style
    return max(candidates, key=lambda s: s.guide)  # newest guide year sorts last


def _text(value) -> str | None:
    return None if value is None else str(value)


def _finding(check: str, status: str, message: str, **extra) -> dict:
    return {"check": check, "status": status, "message": message, **extra}


def run_checks(
    db: Session, user: User, version_id: uuid.UUID, what_if_style: str | None = None
) -> dict:
    """``what_if_style`` checks the same recipe against another style's ranges."""
    version = get_owned_version(db, user, version_id)
    outputs = version.calculation_outputs or {}
    findings: list[dict] = []
    if what_if_style:
        style = _style(db, user, SimpleNamespace(style_name=what_if_style, source_record=None))
        if style is None:
            raise ValidationConflictError(f"No BJCP ranges for style '{what_if_style}'")
    else:
        style = _style(db, user, version)

    if not outputs:
        findings.append(
            _finding(
                "calculations",
                "missing",
                "No calculated numbers yet; give the version an equipment profile and batch size.",
            )
        )
    if version.style_name and style is None:
        findings.append(
            _finding(
                "style",
                "missing",
                f"No BJCP ranges for style '{version.style_name}'. "
                "Pick a BJCP style name in Edit to check the numbers.",
            )
        )
    if style is not None and outputs:
        for key, prefix, label, places, low_advice, high_advice in STYLE_METRICS:
            low = getattr(style, f"{prefix}_min")
            high = getattr(style, f"{prefix}_max")
            if key not in outputs or low is None or high is None:
                continue
            value = Decimal(outputs[key])
            shown = round(value, places)
            expected = f"{round(low, places)}-{round(high, places)}"
            if value < low:
                status, message = "low", f"{label} {shown} is below {expected}; {low_advice}."
            elif value > high:
                status, message = "high", f"{label} {shown} is above {expected}; {high_advice}."
            else:
                status, message = "ok", f"{label} {shown} is within {expected}."
            findings.append(_finding(prefix, status, message, value=str(shown), expected=expected))
        carbonation = version.target_carbonation_volumes
        low, high = style.carbonation_min, style.carbonation_max
        if carbonation is not None and low is not None and high is not None:
            status = "low" if carbonation < low else "high" if carbonation > high else "ok"
            findings.append(
                _finding(
                    "carbonation",
                    status,
                    f"Carbonation {carbonation} volumes vs {low}-{high} for the style.",
                    value=str(carbonation),
                    expected=f"{low}-{high}",
                )
            )

    if outputs.get("og") and outputs.get("ibu_estimate"):
        points = (Decimal(outputs["og"]) - 1) * 1000
        if points > 0:
            ratio = Decimal(outputs["ibu_estimate"]) / points
            balance = (
                "malty"
                if ratio < Decimal("0.4")
                else "bitter"
                if ratio > Decimal("0.9")
                else "balanced"
            )
            findings.append(
                _finding(
                    "balance",
                    "info",
                    f"BU:GU {ratio:.2f} reads {balance}.",
                    value=f"{ratio:.2f}",
                )
            )

    if version.target_mash_ph is None:
        findings.append(_finding("mash_ph", "missing", "No mash pH target set."))
    elif not MASH_PH[0] <= version.target_mash_ph <= MASH_PH[1]:
        findings.append(
            _finding(
                "mash_ph",
                "high" if version.target_mash_ph > MASH_PH[1] else "low",
                f"Mash pH target {version.target_mash_ph} is outside the usual 5.2-5.6.",
                value=str(version.target_mash_ph),
                expected="5.2-5.6",
            )
        )
    if version.target_mash_temperature is None:
        findings.append(_finding("mash_temperature", "missing", "No mash temperature target set."))

    lines = db.execute(
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.recipe_version_id == version.id)
    ).all()
    if any(
        line.use_stage == "WHIRLPOOL"
        and ingredient.category == "HOP"
        and line.whirlpool_temperature_c is None
        for line, ingredient in lines
    ):
        findings.append(
            _finding(
                "whirlpool_temperature",
                "info",
                "Some whirlpool hops have no stand temperature; IBU assumes 80 C (176 F).",
            )
        )
    if not any(ingredient.category == "YEAST" for _line, ingredient in lines):
        findings.append(_finding("yeast", "missing", "No yeast on the recipe."))

    return {
        "recipe_version_id": version.id,
        "style": None
        if style is None
        else {
            "name": style.name,
            "guide": style.guide,
            "code": style.code,
            "source": getattr(style, "source", "imported"),
            "ranges": {
                prefix: [
                    _text(getattr(style, f"{prefix}_min")),
                    _text(getattr(style, f"{prefix}_max")),
                ]
                for prefix in ("og", "fg", "abv", "ibu", "srm")
            },
        },
        "findings": findings,
        "summary": {
            status: sum(1 for f in findings if f["status"] == status)
            for status in ("ok", "low", "high", "missing", "info")
        },
    }
