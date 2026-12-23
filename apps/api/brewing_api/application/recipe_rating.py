"""A recipe's star rating, worked out from how its batches turned out.

A batch scores the average of the brewer's own 1-5 stars and its tasting scores (the
50-point sheet divided by 10). The recipe is the average of its scored batches over
all versions, so nothing is typed in and one much-tasted batch can't outweigh the rest.
"""

from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.errors import NotFoundError
from brewing_api.application.lab import tasting_summaries
from brewing_api.domain.identity.models import User
from brewing_api.domain.lab.models import LabBatch
from brewing_api.domain.recipes.models import Recipe, RecipeVersion


def _rounded(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.1"), ROUND_HALF_UP))


def recipe_ratings(
    db: Session, user: User, recipe_id: uuid.UUID | None = None
) -> dict[uuid.UUID, dict]:
    """Recipe id -> stars and the batches behind them. Recipes with nothing scored are absent."""
    query = (
        select(LabBatch, RecipeVersion.recipe_id, RecipeVersion.version_number)
        .join(RecipeVersion, RecipeVersion.id == LabBatch.recipe_version_id)
        .where(LabBatch.owner_id == user.id)
        .order_by(LabBatch.brew_date.desc().nulls_last(), LabBatch.created_at.desc())
    )
    if recipe_id is not None:
        query = query.where(RecipeVersion.recipe_id == recipe_id)
    rows = db.execute(query).all()
    summaries = tasting_summaries(db, [batch.id for batch, _, _ in rows])
    ratings: dict[uuid.UUID, dict] = {}
    for batch, owner_recipe, version_number in rows:
        average = summaries.get(batch.id, {}).get("average_score")
        parts = [batch.rating] if batch.rating else []
        if average is not None:
            parts.append(average / 10)
        if not parts:
            continue
        entry = ratings.setdefault(owner_recipe, {"stars": None, "batches": []})
        entry["batches"].append(
            {
                "batch_id": batch.id,
                "label": batch.label,
                "version_number": version_number,
                "stars": sum(parts) / len(parts),
                "rating": batch.rating,
                "average_score": average,
            }
        )
    for entry in ratings.values():
        entry["stars"] = _rounded(sum(b["stars"] for b in entry["batches"]) / len(entry["batches"]))
        for batch in entry["batches"]:
            batch["stars"] = _rounded(batch["stars"])
    return ratings


def recipe_rating(db: Session, user: User, recipe_id: uuid.UUID) -> dict:
    if not db.scalar(select(Recipe.id).where(Recipe.id == recipe_id, Recipe.owner_id == user.id)):
        raise NotFoundError("Recipe not found")
    return recipe_ratings(db, user, recipe_id).get(recipe_id, {"stars": None, "batches": []})
