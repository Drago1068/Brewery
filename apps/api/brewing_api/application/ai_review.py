"""AI recipe review: one Claude call over the recipe, its checks, its taste target
and every tasting of its batches.

Advice only. The review is stored next to the version and never edits it; the
brewer decides what goes into the next version. The model sits behind a small
Reviewer interface so it can be swapped or faked in tests.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Literal, Protocol

from calculations.brewing import specific_gravity_to_plato
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.brewing_core import get_owned_version
from brewing_api.application.errors import DomainError
from brewing_api.application.recipe_checks import run_checks
from brewing_api.domain.ai.models import AiReview
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.lab.models import LabBatch, SensoryTarget, Tasting
from brewing_api.domain.recipes.models import Recipe, RecipeIngredient

GRAMS_PER_LB = Decimal("453.59237")
GRAMS_PER_OZ = Decimal("28.349523125")
LITERS_PER_GAL = Decimal("3.785411784")


class Suggestion(BaseModel):
    area: Literal["grist", "hops", "water", "mash", "yeast", "fermentation", "process", "other"]
    change: str = Field(description="One concrete change for the next version, in US units")
    why: str = Field(description="The evidence: a check, a tasting note, or brewing practice")
    confidence: Literal["low", "medium", "high"]


class RecipeReview(BaseModel):
    summary: str = Field(description="Two or three sentences: how this recipe reads overall")
    strengths: list[str]
    suggestions: list[Suggestion] = Field(description="Most important first, at most five")
    watch_for: list[str] = Field(description="What to taste or measure on the next batch")


class Reviewer(Protocol):
    model: str

    def review(self, context: dict) -> RecipeReview: ...


SYSTEM_PROMPT = """You review homebrew recipes for an experienced all-grain brewer \
(10-gallon batches) who wants to brew better beer, batch after batch.

You get one recipe version as JSON: the app's calculated numbers, the ingredients, \
the style ranges and rule checks, the brewer's taste target, and every logged batch \
with its measured gravities and tastings (BJCP-style scores, off-flavors, comments, \
and a 1-5 rating of how close the beer came to the target).

How to review:
- Ground every point in the data. Tastings and measured results outweigh estimates; \
say which piece of evidence each suggestion rests on.
- Suggest changes for the next version only. Never rewrite the whole recipe; at most \
five changes, most important first, each small enough to test in one batch.
- Use US units (lb, oz, gal, F) and give gravity as SG with Plato in brackets.
- If there are no batches or tastings yet, review the design against the style and \
target, and say what to taste for on the first batch.
- If a check says something is missing (mash pH, mash temperature), treat that as a \
gap in the record, not a brewing fault.
- Be direct and brief. No praise padding."""


def _us_amount(amount: Decimal, unit: str) -> str:
    if unit == "g":
        if amount >= GRAMS_PER_LB:
            return f"{amount / GRAMS_PER_LB:.2f} lb"
        return f"{amount / GRAMS_PER_OZ:.2f} oz"
    if unit == "L":
        return f"{amount / LITERS_PER_GAL:.2f} gal"
    return f"{amount.normalize()} {unit}"


def _gravity(value) -> str | None:
    if value in (None, ""):
        return None
    sg = Decimal(str(value))
    return f"{sg:.3f} ({specific_gravity_to_plato(sg):.1f} P)"


def _tasting(t: Tasting) -> dict:
    scores = {
        section: getattr(t, f"{section}_score")
        for section in ("aroma", "appearance", "flavor", "mouthfeel", "overall")
        if getattr(t, f"{section}_score") is not None
    }
    return {
        "date": t.tasted_on.isoformat(),
        "source": t.source,
        "blind": t.blind,
        "total_of_50": t.total_score,
        "scores": scores,
        "off_flavors": t.off_flavors,
        "comments": t.comments,
        "target_match_1_to_5": t.target_match,
        "competition": t.competition,
        "place": t.place,
        "notes": t.notes,
    }


def build_context(db: Session, user: User, version_id: uuid.UUID) -> dict:
    """Everything the reviewer sees, as plain JSON (no ids, no personal data)."""
    version = get_owned_version(db, user, version_id)
    recipe = db.get(Recipe, version.recipe_id)
    outputs = version.calculation_outputs or {}
    lines = db.execute(
        select(RecipeIngredient, Ingredient)
        .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
        .where(RecipeIngredient.recipe_version_id == version.id)
    ).all()
    ingredients = []
    for line, ingredient in lines:
        entry = {
            "name": ingredient.name,
            "category": ingredient.category,
            "amount": _us_amount(line.amount, line.unit),
            "use": line.use_stage,
        }
        if line.timing_minutes is not None:
            entry["minutes"] = line.timing_minutes
        if line.hop_alpha_acid_percent is not None:
            entry["alpha_acid_percent"] = float(line.hop_alpha_acid_percent)
        if line.whirlpool_temperature_c is not None:
            entry["whirlpool_f"] = round(float(line.whirlpool_temperature_c) * 1.8 + 32)
        color = (ingredient.attributes or {}).get("color_lovibond")
        if color is not None:
            entry["color_lovibond"] = color
        ingredients.append(entry)

    checks = run_checks(db, user, version.id)
    target = db.scalar(select(SensoryTarget).where(SensoryTarget.recipe_version_id == version.id))
    batches = []
    for batch in db.scalars(
        select(LabBatch)
        .where(LabBatch.owner_id == user.id, LabBatch.recipe_version_id == version.id)
        .order_by(LabBatch.brew_date, LabBatch.created_at)
    ):
        tastings = db.scalars(
            select(Tasting).where(Tasting.batch_id == batch.id).order_by(Tasting.tasted_on)
        )
        batches.append(
            {
                "label": batch.label,
                "brew_date": batch.brew_date.isoformat() if batch.brew_date else None,
                "measured_og": _gravity(batch.og),
                "measured_fg": _gravity(batch.fg),
                "fermenter_gal": round(float(batch.fermenter_volume_liters / LITERS_PER_GAL), 2)
                if batch.fermenter_volume_liters
                else None,
                "notes": batch.notes,
                "tastings": [_tasting(t) for t in tastings],
            }
        )

    mash_f = version.target_mash_temperature
    return {
        "recipe": {
            "name": recipe.name,
            "version": version.version_number,
            "style": checks["style"],
            "batch_gal": round(float(version.batch_size_liters / LITERS_PER_GAL), 2)
            if version.batch_size_liters
            else None,
            "boil_minutes": version.boil_duration_minutes,
            "mash_target_f": float(mash_f) if mash_f is not None else None,
            "mash_ph_target": float(version.target_mash_ph) if version.target_mash_ph else None,
            "notes": version.notes,
        },
        "calculated": {
            "og": _gravity(outputs.get("og")),
            "fg": _gravity(outputs.get("fg_estimate")),
            "abv_percent": outputs.get("abv_percent_estimate"),
            "ibu": outputs.get("ibu_estimate"),
            "color_srm": outputs.get("color_srm_estimate"),
        },
        "ingredients": ingredients,
        "checks": [
            {k: v for k, v in finding.items() if k in ("check", "status", "message")}
            for finding in checks["findings"]
        ],
        "taste_target": None
        if target is None
        else {
            "summary": target.summary,
            "aroma": target.aroma,
            "appearance": target.appearance,
            "flavor": target.flavor,
            "mouthfeel": target.mouthfeel,
            "descriptors_0_to_5": target.descriptors,
        },
        "batches": batches,
    }


def ask_claude(
    client, model: str, system: str, prompt: str, output_format, what: str, max_tokens: int = 16000
):
    """One structured-output call to Claude; API failures become DomainErrors the app
    shows as plain messages. ``what`` names the task in those messages."""
    import anthropic

    try:
        response = client.beta.messages.parse(
            model=model,
            max_tokens=max_tokens,
            system=system,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            # On a policy decline, let the API retry on its default fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
            output_format=output_format,
        )
    except anthropic.AuthenticationError as exc:
        raise DomainError("The AI key was rejected; check ANTHROPIC_API_KEY", 502) from exc
    except anthropic.RateLimitError as exc:
        raise DomainError("The AI service is busy; try again in a minute", 503) from exc
    except anthropic.APIStatusError as exc:
        raise DomainError(f"The AI service failed ({exc.status_code})", 502) from exc
    except anthropic.APIConnectionError as exc:
        raise DomainError("Could not reach the AI service", 502) from exc
    except ValueError as exc:  # cut off mid-answer, so it doesn't fit the format
        raise DomainError(f"The AI {what} came back incomplete; try again", 502) from exc
    if response.stop_reason == "refusal":
        raise DomainError(f"The AI declined the {what}", 502)
    if response.parsed_output is None:
        raise DomainError(f"The AI {what} came back incomplete ({response.stop_reason})", 502)
    return response.parsed_output


class AnthropicReviewer:
    """Claude via the official SDK, with structured output so the review always parses."""

    def __init__(self, api_key: str, model: str) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def review(self, context: dict) -> RecipeReview:
        import json

        prompt = "Review this recipe version.\n\n" + json.dumps(context, indent=1, default=str)
        return ask_claude(self._client, self.model, SYSTEM_PROMPT, prompt, RecipeReview, "review")


def request_review(db: Session, user: User, version_id: uuid.UUID, reviewer: Reviewer) -> AiReview:
    context = build_context(db, user, version_id)
    result = reviewer.review(context)
    record = AiReview(
        owner_id=user.id,
        recipe_version_id=version_id,
        model=reviewer.model,
        review=result.model_dump(),
        context=context,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_reviews(db: Session, user: User, version_id: uuid.UUID) -> list[AiReview]:
    get_owned_version(db, user, version_id)
    return list(
        db.scalars(
            select(AiReview)
            .where(AiReview.owner_id == user.id, AiReview.recipe_version_id == version_id)
            .order_by(AiReview.created_at.desc())
        )
    )
