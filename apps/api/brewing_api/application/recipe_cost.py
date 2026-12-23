"""What a batch of a recipe version costs, from the prices on the brewer's stock lots
(BeerSmith's "Cost" panel). Lines without a known price are listed, not guessed."""

import uuid
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.recipes import get_owned_version
from brewing_api.application.stock import _price, _unit_prices
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.recipes.models import RecipeIngredient

LITERS_PER_PINT = Decimal("0.473176473")
CENTS = Decimal("0.01")


def recipe_cost(db: Session, user: User, version_id: uuid.UUID) -> dict:
    version = get_owned_version(db, user, version_id)
    prices = _unit_prices(db, user)
    lines = []
    total = Decimal("0")
    missing = 0
    for line in db.scalars(
        select(RecipeIngredient).where(RecipeIngredient.recipe_version_id == version.id)
    ):
        ingredient = db.get(Ingredient, line.ingredient_id)
        price = _price(ingredient, prices)
        cost = None if price is None else (line.amount * price).quantize(CENTS)
        if cost is None:
            missing += 1
        else:
            total += cost
        lines.append(
            {
                "ingredient_id": ingredient.id,
                "name": ingredient.name,
                "category": ingredient.category,
                "amount": line.amount,
                "unit": line.unit,
                "price_per_unit": None if price is None else price.quantize(Decimal("0.000001")),
                "cost": cost,
            }
        )
    liters = version.batch_size_liters
    per_pint = (total * LITERS_PER_PINT / liters).quantize(CENTS) if liters and total > 0 else None
    return {
        "recipe_version_id": version.id,
        "total": total.quantize(CENTS),
        "per_pint": per_pint,
        "batch_size_liters": liters,
        "lines": lines,
        "lines_without_price": missing,
    }
