"""AI recipe review: one AI call over the recipe, its checks, its taste target
and every tasting of its batches.

Advice only. The review is stored next to the version and never edits it; the
brewer decides what goes into the next version. The model sits behind a small
Reviewer interface so it can be swapped or faked in tests.
"""

from __future__ import annotations

import json
import uuid
from decimal import Decimal
from typing import Literal, Protocol

from calculations.brewing import specific_gravity_to_plato
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.ai_client import AiClient
from brewing_api.application.brewing_core import get_owned_version
from brewing_api.application.errors import NotFoundError
from brewing_api.application.recipe_checks import run_checks
from brewing_api.domain.ai.models import AiReview, AiReviewMessage
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.lab.models import LabBatch, SensoryTarget, Tasting
from brewing_api.domain.recipes.models import Recipe, RecipeIngredient

GRAMS_PER_LB = Decimal("453.59237")
GRAMS_PER_OZ = Decimal("28.349523125")
LITERS_PER_GAL = Decimal("3.785411784")
# How many earlier questions go back to the AI with a new one.
EARLIER_QUESTIONS = 10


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


class WhatIfReview(RecipeReview):
    style_change: list[str] = Field(
        description="What judging it as the asked style changes compared with its own style: "
        "what was a fault and no longer is, what was fine and is now off. At most five"
    )


class ReviewAnswer(BaseModel):
    answer: str = Field(description="The answer in plain sentences, no markdown")
    suggestions: list[Suggestion] = Field(
        description="Concrete recipe changes that follow from the answer, at most three. "
        "Empty when the question doesn't call for a change"
    )


class Reviewer(Protocol):
    model: str

    def review(self, context: dict) -> RecipeReview: ...

    def answer(
        self, context: dict, review: dict, earlier: list[dict], question: str
    ) -> ReviewAnswer: ...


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

WHAT_IF_PROMPT = """

This time the brewer asks a "what if": judge the recipe as the asked style in \
"what_if", not as its own style. The style ranges and checks are already those of the \
asked style. The recipe itself is unchanged.
- Judge it afresh as that style, and suggest what would turn it into a good example. \
These changes may be bigger than usual; group changes that belong together.
- The taste target, batches and tastings were made for its own style. Use them as facts \
about this recipe, not as faults in the asked style.
- In style_change, say how the feedback differs from judging it as its own style. When \
"review_as_own_style" is there, compare with that review and stay consistent with it \
unless the data says otherwise."""

ANSWER_PROMPT = """

You already gave the review below. Now the brewer asks a follow-up question about it. \
Answer that question and nothing else.
- If they ask "what if" about an ingredient, amount, process or style, say what would \
change in the beer and in your feedback, and whether you would do it.
- The app calculates OG, IBU and color, you don't. When you estimate a number, say it is \
a rough estimate that the recipe editor can check.
- If their question shows that your review was wrong, say so. If they push back and the \
data still supports the review, say that too.
- If the data can't answer it, say what to measure or taste.
- Keep it under 200 words."""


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


def build_context(
    db: Session, user: User, version_id: uuid.UUID, what_if_style: str | None = None
) -> dict:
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

    checks = run_checks(db, user, version.id, what_if_style)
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
    context = {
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
    if what_if_style:
        context["what_if"] = {
            "asked_style": checks["style"]["name"],
            "own_style": version.style_name,
        }
    return context


class AiReviewer:
    def __init__(self, client: AiClient) -> None:
        self._client = client

    @property
    def model(self) -> str:
        return self._client.model

    def review(self, context: dict) -> RecipeReview:
        prompt = "Review this recipe version.\n\n" + _json(context)
        if "what_if" in context:
            return self._client.ask(SYSTEM_PROMPT + WHAT_IF_PROMPT, prompt, WhatIfReview, "review")
        return self._client.ask(SYSTEM_PROMPT, prompt, RecipeReview, "review")

    def answer(
        self, context: dict, review: dict, earlier: list[dict], question: str
    ) -> ReviewAnswer:
        parts = ["The recipe version:\n" + _json(context), "Your review:\n" + _json(review)]
        if earlier:
            parts.append("Earlier questions and your answers:\n" + _json(earlier))
        parts.append("The brewer's question:\n" + question)
        system = SYSTEM_PROMPT + (WHAT_IF_PROMPT if "what_if" in context else "") + ANSWER_PROMPT
        return self._client.ask(system, "\n\n".join(parts), ReviewAnswer, "answer")


def _json(value) -> str:
    return json.dumps(value, indent=1, default=str)


def request_review(
    db: Session,
    user: User,
    version_id: uuid.UUID,
    reviewer: Reviewer,
    what_if_style: str | None = None,
) -> AiReview:
    """Review the version, as its own style or as another one ("what if")."""
    own_style = get_owned_version(db, user, version_id).style_name
    if what_if_style and own_style and what_if_style.lower() == own_style.lower():
        what_if_style = None
    context = build_context(db, user, version_id, what_if_style)
    if what_if_style:
        own = next((r for r in list_reviews(db, user, version_id) if not r.what_if_style), None)
        if own is not None:
            context["what_if"]["review_as_own_style"] = own.review
    result = reviewer.review(context)
    record = AiReview(
        owner_id=user.id,
        recipe_version_id=version_id,
        model=reviewer.model,
        review=result.model_dump(),
        context=context,
        what_if_style=what_if_style,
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


def ask_about_review(
    db: Session, user: User, review_id: uuid.UUID, question: str, reviewer: Reviewer
) -> AiReviewMessage:
    """Answer a follow-up question. The recipe facts are read again, so a tasting logged
    since the review counts."""
    record = db.scalar(
        select(AiReview).where(AiReview.id == review_id, AiReview.owner_id == user.id)
    )
    if record is None:
        raise NotFoundError("Review not found")
    context = build_context(db, user, record.recipe_version_id, record.what_if_style)
    earlier = [
        {"question": message.question, "answer": message.answer}
        for message in record.messages[-EARLIER_QUESTIONS:]
    ]
    result = reviewer.answer(context, record.review, earlier, question)
    message = AiReviewMessage(
        owner_id=user.id,
        review_id=record.id,
        model=reviewer.model,
        question=question,
        answer=result.model_dump(),
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message
