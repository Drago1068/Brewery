"""AI recipe ideas from what is on the shelf: which of the brewer's own recipes to brew
next, and new recipes built around the inventory.

The model picks numbered items from the inventory and library; it never invents an
ingredient. The server turns those numbers into recipe lines, calculates OG, IBU and the
rest with the same code as the recipe editor, and compares the lines with stock each time
the ideas are shown. Nothing becomes a recipe until the brewer opens an idea in the
editor and saves it.
"""

from __future__ import annotations

import json
import math
import uuid
from collections import Counter, defaultdict
from decimal import Decimal
from types import SimpleNamespace
from typing import Literal, Protocol

from calculations import fermentable_gravity_points
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from brewing_api.application.ai_review import (
    GRAMS_PER_LB,
    GRAMS_PER_OZ,
    ask_claude,
)
from brewing_api.application.batch_diagnosis import _c, _f, _gal
from brewing_api.application.brewing_core import hop_line_ibu
from brewing_api.application.errors import DomainError, NotFoundError
from brewing_api.application.recipe_preview import preview
from brewing_api.application.stock import (
    ZERO,
    _lot_remaining,
    _need_lines,
    brewable_recipes,
    list_stock,
)
from brewing_api.application.style_library import find_style
from brewing_api.domain.ai.models import RecipeIdeas
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient, IngredientLot
from brewing_api.domain.lab.models import LabBatch
from brewing_api.domain.recipes.models import Recipe, RecipeIngredient, RecipeVersion
from brewing_api.platform.time import utc_now

LITERS_PER_FL_OZ = Decimal("0.0295735295625")
BUYABLE = {"FERMENTABLE", "ADJUNCT", "HOP", "YEAST"}
DEFAULT_ATTENUATION = Decimal("0.75")
MAX_PICKS = 3
MAX_NEW = 3
RUNS_SHOWN = 5
# A BeerSmith library holds thousands of items and hundreds of recipes; sending them all
# costs several times more per question. See _worth_buying and MAX_RECIPES.
KNOWN_ENOUGH = 40
MAX_RECIPES = 100

# ---------- what the model answers ----------


class RecipePick(BaseModel):
    recipe: int = Field(description="Recipe number from my_recipes")
    why: str = Field(description="One or two sentences: why brew this one now")
    swaps: list[str] = Field(
        description="Stand-ins from the shelf for what is missing, one per entry with the "
        "amount, e.g. '2 oz Azacca for the Citra'. Empty when none are needed"
    )


class IdeaLine(BaseModel):
    item: int = Field(description="Item number from on_the_shelf or can_be_bought")
    amount: float = Field(description="In the unit shown for that item (lb, oz, fl oz or each)")
    use: Literal[
        "MASH", "FIRST_WORT", "BOIL", "WHIRLPOOL", "DRY_HOP", "FERMENTATION", "MISCELLANEOUS"
    ]
    minutes: int | None = Field(
        default=None,
        description="Boil or whirlpool minutes; for a dry hop the contact time in minutes "
        "(days x 1440, at most 10080)",
    )
    whirlpool_f: float | None = Field(default=None, description="Whirlpool hops only")


class NewRecipe(BaseModel):
    name: str = Field(description="A short recipe name")
    style: str = Field(description="The closest BJCP 2021 style name, exactly as BJCP writes it")
    pitch: str = Field(description="One sentence: what the beer tastes like")
    why: str = Field(description="One or two sentences: why it suits this inventory")
    lines: list[IdeaLine]
    mash_f: float
    mash_minutes: int
    boil_minutes: int
    ferment_f: float
    ferment_days: int
    watch_for: str = Field(description="The one thing most likely to go wrong, and the fix")


class IdeasAnswer(BaseModel):
    my_recipes: list[RecipePick] = Field(description="Best first, at most three")
    new_recipes: list[NewRecipe] = Field(description="Best first, two or three")


class IdeaMaker(Protocol):
    model: str

    def suggest(self, context: dict) -> IdeasAnswer: ...


SYSTEM_PROMPT = """You help an experienced all-grain homebrewer decide what to brew next \
from what is already on the shelf.

You get JSON: the brewhouse, the brewer's wish (may be empty), how many different \
ingredients they are willing to buy, a numbered list of what is on the shelf, a numbered \
list of library ingredients they could buy, and their own recipes with what each \
is missing (the ones closest to brewable, at most 100).

Each can_be_bought entry reads "number: name, unit, specs"; pts is \
gravity_points_per_unit and ibu is ibu_per_oz_60min.

Answer with two lists.

my_recipes: up to three of the brewer's own recipes worth brewing now. Weigh how little is \
missing, how well it rated, how long since it was brewed and the wish. Offer a swap only \
when the stand-in does the same job in the beer. Leave the list empty when nothing fits.

new_recipes: two or three new recipes that differ clearly from each other and from the \
brewer's own.
- Use only item numbers from the lists. Never use more of a shelf item than is there. \
An item from can_be_bought counts as one bought ingredient, and so does needing more of a \
shelf item than is there. Stay within max_ingredients_to_buy (null means no limit).
- A recipe has to work as beer first. Shelves are often full of specialty malt and hops \
and short of base malt: keep specialty malt in sensible proportions and make the base malt \
the thing to buy. If the buying limit makes a sound recipe impossible, return fewer.
- Hit a gravity that suits the style for the whole batch. gravity_points_per_unit is what \
one lb of that item adds to the OG in this brewhouse, so OG = 1 + the sum / 1000. \
ibu_per_oz_60min is for a 60 minute boil at 1.050; 20 minutes gives about 60% of it, \
5 minutes about 20%.
- Prefer hops and yeast with the oldest dates and opened or odd amounts worth using up. \
Old hops have lost alpha and aroma: use them for bittering or in larger late additions.
- Include enough yeast for the batch and gravity, and enough enzymes to convert adjuncts.
- Skip water salts unless they matter to the style; the app has a water tool.

The wish is the brewer's preference about the beer. US units. Be direct and brief, no \
praise padding."""


# ---------- what the model sees ----------


def _unit(category: str, unit: str) -> tuple[str, Decimal]:
    """The unit the model works in and the stored units in one of it."""
    if unit == "g":
        bulk = category in ("FERMENTABLE", "ADJUNCT")
        return ("lb", GRAMS_PER_LB) if bulk else ("oz", GRAMS_PER_OZ)
    if unit == "L":
        return "fl oz", LITERS_PER_FL_OZ
    return "each", Decimal(1)


def _equipment(db: Session, user: User, equipment_id: uuid.UUID | None) -> EquipmentProfile:
    """The profile asked for, else the default one."""
    query = select(EquipmentProfile).where(EquipmentProfile.owner_id == user.id)
    if equipment_id is not None:
        query = query.where(EquipmentProfile.id == equipment_id)
    equipment = db.scalar(
        query.order_by(EquipmentProfile.is_default.desc(), EquipmentProfile.name).limit(1)
    )
    if equipment is None and equipment_id is not None:
        raise NotFoundError("Equipment profile not found")
    if equipment is None:
        raise DomainError(
            "Add an equipment profile first (Settings > Equipment), so ideas fit your batch size",
            422,
        )
    return equipment


def _dates(db: Session, user: User, ingredient_ids: list) -> dict[uuid.UUID, dict]:
    """The earliest purchase and best-by dates among the lots with something left."""
    remaining = _lot_remaining(db, user, ingredient_ids)
    dates: dict[uuid.UUID, dict] = defaultdict(dict)
    for lot in db.scalars(
        select(IngredientLot).where(
            IngredientLot.owner_id == user.id, IngredientLot.ingredient_id.in_(ingredient_ids)
        )
    ):
        if remaining.get(lot.id, ZERO) <= 0:
            continue
        best_by = lot.best_by_date or lot.yeast_expiration_date
        for key, value in (("bought", lot.purchase_date), ("best_by", best_by)):
            if value:
                known = dates[lot.ingredient_id].get(key)
                dates[lot.ingredient_id][key] = min(known or value.isoformat(), value.isoformat())
    return dates


def _item(number: int, row: dict, ingredient: Ingredient, equipment: EquipmentProfile) -> dict:
    """One ingredient as the model sees it, with what a unit of it does to this batch."""
    unit, factor = _unit(row["category"], row["unit"])
    specs = ingredient.attributes or {}
    entry = {"item": number, "name": row["name"], "type": row["category"].lower(), "unit": unit}
    if row["manufacturer"] and row["manufacturer"].lower() not in row["name"].lower():
        entry["maker"] = row["manufacturer"]
    batch = equipment.default_batch_liters
    if row["category"] == "FERMENTABLE" and specs.get("potential_ppg"):
        points = fermentable_gravity_points(
            Decimal(str(specs["potential_ppg"])), factor, batch, equipment.brewhouse_efficiency
        )
        entry["gravity_points_per_unit"] = round(float(points), 2)
        for key in ("color_lovibond", "max_in_batch_percent"):
            if specs.get(key):
                entry[key] = specs[key]
    elif row["category"] == "HOP" and specs.get("alpha_acid_percent"):
        entry["alpha_acid_percent"] = specs["alpha_acid_percent"]
        line = SimpleNamespace(amount=factor, use_stage="BOIL", timing_minutes=60)
        ibu = hop_line_ibu(line, ingredient, None, Decimal("1.050"), batch, equipment)
        entry["ibu_per_oz_60min"] = round(float(ibu), 1)
    elif row["category"] == "YEAST":
        low, high = specs.get("min_attenuation_percent"), specs.get("max_attenuation_percent")
        if low and high:
            entry["attenuation_percent"] = f"{low}-{high}"
        cool, warm = specs.get("min_temperature_c"), specs.get("max_temperature_c")
        if cool and warm:
            entry["temp_f"] = f"{_f(cool)}-{_f(warm)}"
        if specs.get("yeast_form"):
            entry["form"] = specs["yeast_form"]
    return entry


def _short(entry: dict) -> str:
    """The same facts in one line, for the long list of things to buy."""
    parts = [entry["name"], entry["unit"]]
    for key, text in (
        ("gravity_points_per_unit", "{} pts"),
        ("color_lovibond", "{} L"),
        ("max_in_batch_percent", "max {}%"),
        ("alpha_acid_percent", "{}% AA"),
        ("ibu_per_oz_60min", "{} ibu"),
        ("attenuation_percent", "{}% att"),
        ("temp_f", "{} F"),
    ):
        if entry.get(key) is not None:
            parts.append(text.format(entry[key]))
    return f"{entry['item']}: {', '.join(parts)}"


def _worth_buying(db: Session, user: User, rows: list[dict]) -> list[dict]:
    """What is not on the shelf but could be bought. Per type, the ingredients the
    brewer's recipes use once there are enough of those to choose from, else the whole
    library. Base malts always, since most new recipes need one."""
    used = set(
        db.scalars(
            select(RecipeIngredient.ingredient_id)
            .join(RecipeVersion, RecipeVersion.id == RecipeIngredient.recipe_version_id)
            .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
            .where(Recipe.owner_id == user.id)
            .distinct()
        )
    )
    missing = [row for row in rows if row["on_hand"] <= 0 and row["category"] in BUYABLE]
    known = Counter(row["category"] for row in missing if row["ingredient_id"] in used)

    def base_malt(row: dict) -> bool:
        specs = row["specs"]
        return (
            row["category"] == "FERMENTABLE"
            and specs.get("type") == "Grain"
            and Decimal(str(specs.get("max_in_batch_percent") or 0)) >= 100
            and Decimal(str(specs.get("color_lovibond") or 0)) <= 10
        )

    return [
        row
        for row in missing
        if row["ingredient_id"] in used or known[row["category"]] < KNOWN_ENOUGH or base_malt(row)
    ]


def _last_brewed(db: Session, user: User) -> dict[uuid.UUID, str]:
    rows = db.execute(
        select(RecipeVersion.recipe_id, func.max(LabBatch.brew_date))
        .join(LabBatch, LabBatch.recipe_version_id == RecipeVersion.id)
        .where(LabBatch.owner_id == user.id)
        .group_by(RecipeVersion.recipe_id)
    )
    return {recipe_id: day.isoformat() for recipe_id, day in rows if day}


def build_context(
    db: Session,
    user: User,
    wish: str | None,
    max_buy: int | None,
    equipment_id: uuid.UUID | None = None,
) -> tuple[dict, dict]:
    """The model's input (plain JSON, no ids) and the private map from its numbers back
    to ingredients and recipes."""
    equipment = _equipment(db, user, equipment_id)
    rows = list_stock(db, user)
    shelf_rows = [row for row in rows if row["on_hand"] > 0]
    if not shelf_rows:
        raise DomainError("Nothing is in stock yet. Add what you have on the Inventory page.", 422)
    ingredients = {
        i.id: i for i in db.scalars(select(Ingredient).where(Ingredient.owner_id == user.id))
    }
    dates = _dates(db, user, [row["ingredient_id"] for row in shelf_rows])
    items: dict[int, Ingredient] = {}
    shelf, buyable = [], []
    for row in shelf_rows:
        number = len(items) + 1
        items[number] = ingredients[row["ingredient_id"]]
        entry = _item(number, row, items[number], equipment)
        entry["on_hand"] = round(float(row["on_hand"] / _unit(row["category"], row["unit"])[1]), 2)
        shelf.append(entry | dates.get(row["ingredient_id"], {}))
    if max_buy != 0:
        for row in _worth_buying(db, user, rows):
            number = len(items) + 1
            items[number] = ingredients[row["ingredient_id"]]
            buyable.append(_short(_item(number, row, items[number], equipment)))

    brewed = _last_brewed(db, user)
    recipes, recipe_map = [], {}
    for number, recipe in enumerate(brewable_recipes(db, user)[:MAX_RECIPES], start=1):
        recipe_map[number] = recipe["recipe_id"]
        entry = {
            "recipe": number,
            "name": recipe["name"],
            "style": recipe["style_name"],
            "abv_percent": round(float(recipe["abv_percent"]), 1)
            if recipe["abv_percent"]
            else None,
            "stars_of_5": recipe["rating"],
            "last_brewed": brewed.get(recipe["recipe_id"]),
            "missing": [],
        }
        for line in recipe["to_buy"]:
            unit, factor = _unit(line["category"], line["unit"])
            entry["missing"].append(f"{float(line['short'] / factor):.2f} {unit} {line['name']}")
        recipes.append({key: value for key, value in entry.items() if value is not None})

    context = {
        "today": utc_now().date().isoformat(),
        "brewhouse": {
            "batch_gal": _gal(equipment.default_batch_liters),
            "brewhouse_efficiency_percent": round(float(equipment.brewhouse_efficiency) * 100, 1),
        },
        "wish": wish,
        "max_ingredients_to_buy": max_buy,
        "on_the_shelf": shelf,
        "can_be_bought": buyable,
        "my_recipes": recipes,
    }
    return context, {"items": items, "recipes": recipe_map, "equipment": equipment}


# ---------- turning the answer into recipes the editor can open ----------


def _attenuation(ingredients: list[Ingredient]) -> Decimal:
    """The yeast's average attenuation, as the recipe editor assumes."""
    for ingredient in ingredients:
        if ingredient.category != "YEAST":
            continue
        specs = ingredient.attributes or {}
        values = [
            Decimal(str(specs[key]))
            for key in ("min_attenuation_percent", "max_attenuation_percent")
            if specs.get(key)
        ]
        if values:
            average = sum(values) / len(values) / 100
            return min(max(average, Decimal("0.3")), Decimal(1)).quantize(Decimal("0.001"))
    return DEFAULT_ATTENUATION


def _within(value: float, low: float, high: float, fallback: float, label: str, notes: list):
    if math.isfinite(value) and low <= value <= high:
        return value
    notes.append(f"Check the {label}: the suggested {value:g} was out of range")
    return fallback


def _resolve_line(line: IdeaLine, items: dict[int, Ingredient], notes: list[str]) -> dict | None:
    ingredient = items.get(line.item)
    if ingredient is None or not math.isfinite(line.amount) or line.amount <= 0:
        name = ingredient.name if ingredient else "an ingredient that is not in your library"
        notes.append(f"Left out {name}: no usable amount" if ingredient else f"Left out {name}")
        return None
    minutes = line.minutes
    if minutes is not None and not 0 <= minutes <= 10080:
        notes.append(f"Check the time for {ingredient.name}")
        minutes = None
    if line.use == "BOIL" and minutes is None:
        notes.append(f"Check the boil time for {ingredient.name}: 60 min was filled in")
        minutes = 60
    whirlpool_c = None
    if line.use == "WHIRLPOOL" and line.whirlpool_f is not None and 100 <= line.whirlpool_f <= 212:
        whirlpool_c = _c(line.whirlpool_f)
    factor = _unit(ingredient.category, ingredient.canonical_unit)[1]
    amount = (Decimal(str(line.amount)) * factor).quantize(Decimal("0.0001"))
    if amount <= 0:
        notes.append(f"Left out {ingredient.name}: no usable amount")
        return None
    return {
        "ingredient_id": str(ingredient.id),
        "amount": str(amount),
        "unit": ingredient.canonical_unit,
        "use_stage": line.use,
        "timing_minutes": minutes,
        "hop_alpha_acid_percent": None,
        "whirlpool_temperature_c": whirlpool_c,
    }


def _off_style(outputs: dict, style: dict | None) -> list[str]:
    """Numbers outside the style's range, in words."""
    if style is None:
        return []
    found = []
    for key, output, label, places in (
        ("og", "og", "OG", 3),
        ("abv", "abv_percent_estimate", "ABV", 1),
        ("ibu", "ibu_estimate", "IBU", 0),
        ("srm", "color_srm_estimate", "Color", 1),
    ):
        low, high = (None if v is None else Decimal(v) for v in style["ranges"][key])
        value = Decimal(outputs[output]).quantize(Decimal(1).scaleb(-places))
        if low is not None and value < low:
            found.append(f"{label} is below the style ({low:.{places}f} to {high:.{places}f})")
        elif high is not None and value > high:
            found.append(f"{label} is above the style ({low:.{places}f} to {high:.{places}f})")
    return found


def resolve_new(db: Session, user: User, idea: NewRecipe, refs: dict) -> dict | None:
    """One new recipe with library ingredients, stored units and our own numbers, or
    None when it can't be brewed as written (no grain, or nothing to calculate)."""
    equipment = refs["equipment"]
    notes: list[str] = []
    lines = [row for line in idea.lines if (row := _resolve_line(line, refs["items"], notes))]
    by_id = {str(i.id): i for i in refs["items"].values()}
    used = [by_id[line["ingredient_id"]] for line in lines]
    boil = int(_within(idea.boil_minutes, 0, 240, 60, "boil time", notes))
    attenuation = _attenuation(used)
    style = find_style(idea.style)
    style_name = style.name if style else idea.style.strip()[:160] or None
    if not any(i.category == "YEAST" for i in used):
        notes.append("Add a yeast: none was picked")
    result = preview(
        db,
        user,
        SimpleNamespace(
            equipment_profile_id=equipment.id,
            source_version_id=None,
            batch_size_liters=equipment.default_batch_liters,
            boil_duration_minutes=boil,
            apparent_attenuation=attenuation,
            carbonation_volumes=None,
            style_name=style_name,
            ingredients=[
                SimpleNamespace(
                    ingredient_id=uuid.UUID(line["ingredient_id"]),
                    amount=Decimal(line["amount"]),
                    unit=line["unit"],
                    use_stage=line["use_stage"],
                    timing_minutes=line["timing_minutes"],
                    whirlpool_temperature_c=line["whirlpool_temperature_c"],
                )
                for line in lines
            ],
        ),
    )
    outputs = result["outputs"]
    if outputs is None:
        return None
    return {
        "name": idea.name.strip()[:160] or "New recipe",
        "style_name": style_name,
        "pitch": idea.pitch,
        "why": idea.why,
        "watch_for": idea.watch_for,
        "lines": lines,
        "equipment_profile_id": str(equipment.id),
        "batch_size_liters": str(equipment.default_batch_liters),
        "boil_minutes": boil,
        "attenuation": str(attenuation),
        "mash": {
            "temperature_c": _c(_within(idea.mash_f, 140, 172, 152, "mash temperature", notes)),
            "minutes": int(_within(idea.mash_minutes, 10, 240, 60, "mash time", notes)),
        },
        "fermentation": {
            "temperature_c": _c(
                _within(idea.ferment_f, 32, 100, 67, "fermentation temperature", notes)
            ),
            "days": int(_within(idea.ferment_days, 1, 365, 14, "fermentation time", notes)),
        },
        "numbers": {
            "og": outputs["og"],
            "fg": outputs["fg_estimate"],
            "abv_percent": outputs["abv_percent_estimate"],
            "ibu": outputs["ibu_estimate"],
            "color_srm": outputs["color_srm_estimate"],
        },
        "checks": _off_style(outputs, result["style"]) + notes,
        "saved_version_id": None,
    }


class AnthropicIdeaMaker:
    def __init__(self, api_key: str, model: str) -> None:
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key)
        self.model = model

    def suggest(self, context: dict) -> IdeasAnswer:
        prompt = "What should I brew next?\n\n" + json.dumps(
            context, default=str, ensure_ascii=False
        )
        return ask_claude(
            self._client,
            self.model,
            SYSTEM_PROMPT,
            prompt,
            IdeasAnswer,
            "recipe ideas",
            max_tokens=20000,
        )


def request_ideas(
    db: Session,
    user: User,
    wish: str | None,
    max_buy: int | None,
    equipment_id: uuid.UUID | None,
    maker: IdeaMaker,
) -> dict:
    wish = (wish or "").strip() or None
    context, refs = build_context(db, user, wish, max_buy, equipment_id)
    answer = maker.suggest(context)
    picks, seen = [], set()
    for pick in answer.my_recipes:
        recipe_id = refs["recipes"].get(pick.recipe)
        if recipe_id is None or recipe_id in seen:
            continue
        seen.add(recipe_id)
        picks.append({"recipe_id": str(recipe_id), "why": pick.why, "swaps": pick.swaps})
    new = [
        idea
        for proposed in answer.new_recipes[:MAX_NEW]
        if (idea := resolve_new(db, user, proposed, refs))
    ]
    if not picks and not new:
        raise DomainError("The AI had no workable idea for this. Allow more to buy, or ask again.")
    record = RecipeIdeas(
        owner_id=user.id,
        model=maker.model,
        wish=wish,
        max_buy=max_buy,
        ideas={"my_recipes": picks[:MAX_PICKS], "new_recipes": new},
        context=context,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return _views(db, user, [record])[0]


# ---------- showing ideas, against today's stock ----------


def _views(db: Session, user: User, records: list[RecipeIdeas]) -> list[dict]:
    """Ideas as asked, with what is on hand and to buy worked out from stock now."""
    if not records:
        return []
    rows = {row["ingredient_id"]: row for row in list_stock(db, user)}
    recipes = {recipe["recipe_id"]: recipe for recipe in brewable_recipes(db, user)}
    saved = [
        uuid.UUID(idea["saved_version_id"])
        for record in records
        for idea in record.ideas["new_recipes"]
        if idea["saved_version_id"]
    ]
    still_there = {
        str(version_id)
        for version_id in db.scalars(
            select(RecipeVersion.id)
            .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
            .where(RecipeVersion.id.in_(saved), Recipe.owner_id == user.id)
        )
    }
    views = []
    for record in records:
        picks = [
            {**pick, "recipe": recipes[recipe_id]}
            for pick in record.ideas["my_recipes"]
            if (recipe_id := uuid.UUID(pick["recipe_id"])) in recipes
        ]
        new = []
        for idea in record.ideas["new_recipes"]:
            needed: dict[uuid.UUID, Decimal] = defaultdict(lambda: ZERO)
            for line in idea["lines"]:
                needed[uuid.UUID(line["ingredient_id"])] += Decimal(line["amount"])
            known = {key: amount for key, amount in needed.items() if key in rows}
            saved_id = idea["saved_version_id"]
            new.append(
                {
                    **idea,
                    "stock": _need_lines(known, rows),
                    "saved_version_id": saved_id if saved_id in still_there else None,
                }
            )
        views.append(
            {
                "id": record.id,
                "created_at": record.created_at,
                "model": record.model,
                "wish": record.wish,
                "max_buy": record.max_buy,
                "my_recipes": picks,
                "new_recipes": new,
            }
        )
    return views


def list_ideas(db: Session, user: User) -> list[dict]:
    records = list(
        db.scalars(
            select(RecipeIdeas)
            .where(RecipeIdeas.owner_id == user.id)
            .order_by(RecipeIdeas.created_at.desc())
            .limit(RUNS_SHOWN)
        )
    )
    return _views(db, user, records)


def _owned_idea(db: Session, user: User, ideas_id: uuid.UUID, number: int) -> RecipeIdeas:
    record = db.get(RecipeIdeas, ideas_id)
    if record is None or record.owner_id != user.id:
        raise NotFoundError("Recipe idea not found")
    if not 1 <= number <= len(record.ideas["new_recipes"]):
        raise NotFoundError("Recipe idea not found")
    return record


def get_idea(db: Session, user: User, ideas_id: uuid.UUID, number: int) -> dict:
    """One new recipe, for the editor to open. Numbers start at 1."""
    record = _owned_idea(db, user, ideas_id, number)
    return _views(db, user, [record])[0]["new_recipes"][number - 1]


def mark_saved(db: Session, user: User, ideas_id: uuid.UUID, number: int, version_id) -> None:
    """The recipe editor saved this idea as a recipe."""
    record = _owned_idea(db, user, ideas_id, number)
    new = [dict(idea) for idea in record.ideas["new_recipes"]]
    new[number - 1]["saved_version_id"] = str(version_id)
    record.ideas = {**record.ideas, "new_recipes": new}
    db.commit()
