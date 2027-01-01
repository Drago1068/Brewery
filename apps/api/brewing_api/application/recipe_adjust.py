"""Plus and minus on a recipe's OG, FG, ABV, IBU and color.

Each press moves one number by one step and changes the amounts behind it, using the same
calculations that save a version. Nothing is saved here. The rules:

- OG and ABV: every fermentable by the same percentage, so the grist keeps its make-up.
  The bittering hops follow, so the IBU stays where it was.
- IBU: the bittering hops (first wort, and boiled 30 minutes or more), so the late hops keep
  their aroma. Without enough of those, all hops that add bitterness.
- Color: the color malts (10 L and up), with the main base malt making up the gravity.
- FG: grain amounts barely move it at a given OG, so the mash temperature and the expected
  attenuation move instead.
"""

from __future__ import annotations

from decimal import Decimal

from calculations import fermentable_gravity_points
from calculations.brewing import kilograms_to_pounds
from sqlalchemy.orm import Session

from brewing_api.application.brewing_core import _ingredient_and_unit, _owned, hop_line_ibu
from brewing_api.application.errors import ValidationConflictError
from brewing_api.application.recipe_actions import DEFAULT_ATTENUATION
from brewing_api.application.recipe_preview import BITTERING_USES, preview
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User

# metric: (preview output, shown decimals, step)
STEPS = {
    "og": ("og", 3, Decimal("0.002")),
    "fg": ("fg_estimate", 3, Decimal("0.001")),
    "abv": ("abv_percent_estimate", 1, Decimal("0.2")),
    "ibu": ("ibu_estimate", 0, Decimal("2")),
    "srm": ("color_srm_estimate", 1, Decimal("0.5")),
}
BITTERING_MINUTES = 30
COLOR_MALT_LOVIBOND = Decimal("10")
MOREY_EXPONENT = Decimal("0.6859")
# Smallest share of an addition a button may leave.
SMALLEST_SHARE = Decimal("0.05")
# Apparent attenuation lost per degree F of mash temperature. Test mashes lost a little over
# 6 points between 148 and 158 F (byo.com/articles/fermentability-advanced-brewing), so this
# is a rule of thumb, used only inside that span.
ATTENUATION_PER_F = Decimal("0.006")
MASH_F = (Decimal("148"), Decimal("158"))


def _percent(factor: Decimal) -> str:
    change = (factor - 1) * 100
    return f"{'up' if change > 0 else 'down'} {abs(change):.1f}%"


class _Recipe:
    def __init__(self, db: Session, user: User, command) -> None:
        self.batch = command.batch_size_liters
        self.equipment = _owned(
            db, EquipmentProfile, user.id, command.equipment_profile_id, "Equipment profile"
        )
        self.lines = [
            (line, _ingredient_and_unit(db, user, line.ingredient_id, line.unit))
            for line in command.ingredients
        ]
        self.factors = [Decimal("1")] * len(self.lines)
        self.grain = [i for i, (_, item) in enumerate(self.lines) if item.category == "FERMENTABLE"]
        self.hops = [
            i
            for i, (line, item) in enumerate(self.lines)
            if item.category == "HOP" and line.use_stage in BITTERING_USES
        ]
        self.bittering = [
            i
            for i in self.hops
            if self.lines[i][0].use_stage == "FIRST_WORT"
            or (
                self.lines[i][0].use_stage == "BOIL"
                and (self.lines[i][0].timing_minutes or 0) >= BITTERING_MINUTES
            )
        ]

    def points(self, index: int) -> Decimal:
        line, item = self.lines[index]
        potential = Decimal(str(item.attributes["potential_ppg"]))
        return fermentable_gravity_points(
            potential, line.amount, self.batch, self.equipment.brewhouse_efficiency
        )

    def lovibond(self, index: int) -> Decimal:
        return Decimal(str(self.lines[index][1].attributes.get("color_lovibond") or 0))

    def scale_grain(self, factor: Decimal) -> str:
        for i in self.grain:
            self.factors[i] = factor
        return f"All grain {_percent(factor)}, same percentages"

    def set_ibu(self, target: Decimal, og: Decimal) -> str | None:
        ibu = {
            i: hop_line_ibu(*self.lines[i], None, og, self.batch, self.equipment) for i in self.hops
        }
        total = sum(ibu.values(), Decimal("0"))
        if total <= 0:
            return None
        bittering = sum((ibu[i] for i in self.bittering), Decimal("0"))
        chosen, what = self.bittering, "Bittering hops"
        factor = (target - (total - bittering)) / bittering if bittering > 0 else Decimal("0")
        if factor < SMALLEST_SHARE:
            chosen, what = self.hops, "All boil and whirlpool hops"
            factor = target / total
        for i in chosen:
            self.factors[i] = factor
        return None if abs(factor - 1) < Decimal("0.0005") else f"{what} {_percent(factor)}"

    def set_color(self, srm: Decimal, target: Decimal) -> str:
        """Solve for two factors: color malts and base malt, with the color as asked and the
        gravity unchanged."""
        colored = [i for i in self.grain if self.lovibond(i) >= COLOR_MALT_LOVIBOND]
        pale = [i for i in self.grain if i not in colored]
        if not colored:
            raise ValidationConflictError(
                "There is no color malt to adjust. Add one of 10 L or more, such as Crystal 40, "
                "then use the buttons"
            )
        if not pale:
            raise ValidationConflictError("There is no base malt to balance the color malt with")
        base = max(pale, key=lambda i: self.lines[i][0].amount)

        def color(i: int) -> Decimal:
            return kilograms_to_pounds(self.lines[i][0].amount / 1000) * self.lovibond(i)

        color_c = sum((color(i) for i in colored), Decimal("0"))
        points_c = sum((self.points(i) for i in colored), Decimal("0"))
        color_b, points_b = color(base), self.points(base)
        total = sum((color(i) for i in self.grain), Decimal("0"))
        wanted = total * (target / srm) ** (1 / MOREY_EXPONENT) - total
        # wanted = (c - 1) * color_c + (b - 1) * color_b, and the points must cancel out.
        change = wanted / (color_c - color_b * points_c / points_b)
        factor, base_factor = 1 + change, 1 - change * points_c / points_b
        if factor < SMALLEST_SHARE or base_factor < SMALLEST_SHARE:
            raise ValidationConflictError("The color malts can't move the color any further")
        for i in colored:
            self.factors[i] = factor
        self.factors[base] = base_factor
        return (
            f"Color malts {_percent(factor)}, "
            f"{self.lines[base][1].name} {_percent(base_factor)} to hold the OG"
        )


def adjust(db: Session, user: User, command) -> dict:
    """New amounts, one per ingredient line (null = unchanged), after one press."""
    before = preview(db, user, command)
    outputs = before["outputs"]
    if outputs is None:
        raise ValidationConflictError(before["message"] or "The recipe can't be calculated yet")
    output, places, step = STEPS[command.metric]
    now = Decimal(outputs[output])
    target = round(now, places) + (step if command.direction == "up" else -step)
    og, ibu = Decimal(outputs["og"]), Decimal(outputs["ibu_estimate"])
    attenuation = command.apparent_attenuation or DEFAULT_ATTENUATION
    mash_c = command.mash_temperature_c
    recipe = _Recipe(db, user, command)
    notes: list[str | None] = []

    if command.metric in ("og", "abv"):
        # Both are proportional to the gravity points.
        factor = (target - 1) / (og - 1) if command.metric == "og" else target / now
        if factor <= 0:
            raise ValidationConflictError("It can't go any lower")
        notes.append(recipe.scale_grain(factor))
        held = recipe.set_ibu(ibu, 1 + (og - 1) * factor)
        if held:
            notes.append(f"{held} to hold {ibu:.0f} IBU")
    elif command.metric == "ibu":
        if ibu <= 0:
            raise ValidationConflictError("Add a boil or whirlpool hop first")
        if target <= 0:
            raise ValidationConflictError("It can't go any lower")
        notes.append(recipe.set_ibu(target, og))
    elif command.metric == "srm":
        if target <= 0 or now <= 0:
            raise ValidationConflictError("It can't go any lower")
        notes.append(recipe.set_color(now, target))
    else:
        new = 1 - (target - 1) / (og - 1)
        if not Decimal("0.3") <= new <= 1:
            raise ValidationConflictError("That is outside what a yeast can do")
        if mash_c is None:
            raise ValidationConflictError("Set a mash temperature first; it is what moves the FG")
        mash_f = mash_c * Decimal("1.8") + 32
        new_f = mash_f + (attenuation - new) / ATTENUATION_PER_F
        if (new_f < MASH_F[0] and new_f < mash_f) or (new_f > MASH_F[1] and new_f > mash_f):
            raise ValidationConflictError(
                f"The mash would be at {new_f:.0f} F, outside {MASH_F[0]}-{MASH_F[1]} F. "
                "Pick a yeast with a different attenuation instead"
            )
        notes.append(
            f"Mash {mash_f:.0f} to {new_f:.0f} F, expected attenuation "
            f"{attenuation * 100:.0f} to {new * 100:.0f}%. Grain and hops unchanged"
        )
        attenuation, mash_c = new, ((new_f - 32) / Decimal("1.8")).quantize(Decimal("0.01"))

    return {
        "amounts": [
            None
            if factor == 1
            else str(max((line.amount * factor).quantize(Decimal("0.0001")), Decimal("0.0001")))
            for (line, _item), factor in zip(recipe.lines, recipe.factors, strict=True)
        ],
        "apparent_attenuation": str(attenuation.quantize(Decimal("0.0001"))),
        "mash_temperature_c": None if mash_c is None else str(mash_c),
        "explanation": ". ".join(note for note in notes if note),
    }
