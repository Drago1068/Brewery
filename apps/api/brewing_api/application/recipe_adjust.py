"""Sliders on a recipe's OG, FG, ABV, IBU and color, and fitting a recipe to a style.

Each step moves one number to a new value and changes the amounts behind it, using the same
calculations that save a version. Nothing is saved here. The rules:

- OG and ABV: every fermentable by the same percentage, so the grist keeps its make-up.
  The bittering hops follow, so the IBU stays where it was.
- IBU: the bittering hops (first wort, and boiled 30 minutes or more), so the late hops keep
  their aroma. Without enough of those, all hops that add bitterness.
- Color: the color malts (10 L and up), with the main base malt making up the gravity.
- FG: grain amounts barely move it at a given OG, so the mash temperature and the expected
  attenuation move instead, as far as the mash range allows.

Fitting to a style moves only the numbers outside its ranges, each to just inside the
nearest end, and says what it could not reach.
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

# metric: (preview output, label, shown decimals)
METRICS = {
    "og": ("og", "OG", 3),
    "fg": ("fg_estimate", "FG", 3),
    "abv": ("abv_percent_estimate", "ABV", 1),
    "ibu": ("ibu_estimate", "IBU", 0),
    "srm": ("color_srm_estimate", "SRM", 1),
}
# FG first and again after OG and ABV, which move it; ABV before the hops, which it also moves.
FIT_ORDER = ("fg", "og", "fg", "abv", "fg", "ibu", "srm")
# How far inside a style range a fitted number lands, as a share of the range.
FIT_MARGIN = Decimal("0.05")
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
                "then use the slider"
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
        short = ""
        if 1 + change < SMALLEST_SHARE:
            change, short = SMALLEST_SHARE - 1, ". The color malts can't take it any lower"
        factor, base_factor = 1 + change, 1 - change * points_c / points_b
        if base_factor < SMALLEST_SHARE:
            raise ValidationConflictError("There is not enough base malt to go any darker")
        for i in colored:
            self.factors[i] = factor
        self.factors[base] = base_factor
        return (
            f"Color malts {_percent(factor)}, "
            f"{self.lines[base][1].name} {_percent(base_factor)} to hold the OG{short}"
        )


class _Session:
    """The recipe as the steps change it."""

    def __init__(self, db: Session, user: User, command) -> None:
        self.db, self.user = db, user
        self.command = command.model_copy(
            update={
                "ingredients": [line.model_copy() for line in command.ingredients],
                "apparent_attenuation": command.apparent_attenuation or DEFAULT_ATTENUATION,
            }
        )
        self.changes: list[dict] = []
        self.problems: list[str] = []
        self.refresh()

    def refresh(self) -> None:
        self.view = preview(self.db, self.user, self.command)
        if self.view["outputs"] is None:
            raise ValidationConflictError(
                self.view["message"] or "The recipe can't be calculated yet"
            )

    def now(self, metric: str) -> Decimal:
        return Decimal(self.view["outputs"][METRICS[metric][0]])

    def move(self, metric: str, target: Decimal) -> None:
        before = self.now(metric)
        recipe = _Recipe(self.db, self.user, self.command)
        notes = self._fg(target) if metric == "fg" else self._amounts(recipe, metric, target)
        for line, factor in zip(self.command.ingredients, recipe.factors, strict=True):
            if factor != 1:
                line.amount = max(
                    (line.amount * factor).quantize(Decimal("0.0001")), Decimal("0.0001")
                )
        self.refresh()
        self.changes.append(
            {
                "metric": metric,
                "before": str(before),
                "after": str(self.now(metric)),
                "explanation": ". ".join(note for note in notes if note),
            }
        )

    def _amounts(self, recipe: _Recipe, metric: str, target: Decimal) -> list[str | None]:
        og, ibu, now = self.now("og"), self.now("ibu"), self.now(metric)
        if now <= 0:
            raise ValidationConflictError(
                "Add a boil or whirlpool hop first"
                if metric == "ibu"
                else f"There is no {METRICS[metric][1]} to adjust yet"
            )
        if metric == "ibu":
            return [recipe.set_ibu(target, og)]
        if metric == "srm":
            return [recipe.set_color(now, target)]
        # OG and ABV are both proportional to the gravity points.
        factor = (target - 1) / (og - 1) if metric == "og" else target / now
        held = recipe.set_ibu(ibu, 1 + (og - 1) * factor)
        return [recipe.scale_grain(factor), f"{held} to hold {ibu:.0f} IBU" if held else None]

    def _fg(self, target: Decimal) -> list[str | None]:
        og, attenuation = self.now("og"), self.command.apparent_attenuation
        if self.command.mash_temperature_c is None:
            raise ValidationConflictError("Set a mash temperature first; it is what moves the FG")
        mash_f = self.command.mash_temperature_c * Decimal("1.8") + 32
        new_f = mash_f + (attenuation - 1 + (target - 1) / (og - 1)) / ATTENUATION_PER_F
        # A mash already outside the span may move back in, never further out.
        allowed = min(max(new_f, min(MASH_F[0], mash_f)), max(MASH_F[1], mash_f))
        short = None
        if allowed != new_f:
            short = (
                f"{allowed:.0f} F is as far as the mash goes; for more, pick a yeast with a "
                "different attenuation"
            )
            if abs(allowed - mash_f) < Decimal("0.05"):
                raise ValidationConflictError(f"The mash is at {mash_f:.0f} F. {short}")
        new = attenuation - (allowed - mash_f) * ATTENUATION_PER_F
        if not Decimal("0.3") <= new <= 1:
            raise ValidationConflictError("That is outside what a yeast can do")
        self.command.apparent_attenuation = new.quantize(Decimal("0.0001"))
        self.command.mash_temperature_c = ((allowed - 32) / Decimal("1.8")).quantize(
            Decimal("0.01")
        )
        return [
            f"Mash {mash_f:.0f} to {allowed:.0f} F, expected attenuation "
            f"{attenuation * 100:.0f} to {new * 100:.0f}%. Grain and hops unchanged",
            short,
        ]

    def fit(self, style_name: str) -> None:
        self.command.style_name = style_name
        self.refresh()
        if self.view["style"] is None:
            raise ValidationConflictError(f"No BJCP ranges for style '{style_name}'")
        moved, blocked = len(self.changes), {}
        for metric in FIT_ORDER:
            target = self._inside(metric)
            if target is None:
                continue
            if metric == "abv":
                # ABV moves the OG with it, so stop where the OG would leave its own range.
                og = self.now("og")
                low, high = self._range("og") or (Decimal("1"), Decimal("1.2"))
                points = (og - 1) * target / self.now("abv")
                points = min(max(points, low - 1), high - 1)
                target = self.now("abv") * points / (og - 1)
            try:
                self.move(metric, target)
            except ValidationConflictError as error:
                blocked[metric] = error.message
        explained = {change["metric"] for change in self.changes[moved:]}
        for metric, (_output, label, places) in METRICS.items():
            if self._inside(metric) is not None:
                problem = f"{label} is still outside the style at {round(self.now(metric), places)}"
                if metric in blocked and metric not in explained:
                    problem += f". {blocked[metric]}"
                self.problems.append(problem)

    def _range(self, metric: str) -> tuple[Decimal, Decimal] | None:
        low, high = self.view["style"]["ranges"][metric]
        return None if low is None or high is None else (Decimal(low), Decimal(high))

    def _inside(self, metric: str) -> Decimal | None:
        """Where a number outside its range should go; None when it is fine as it is."""
        limits = self._range(metric)
        if limits is None:
            return None
        low, high = limits
        margin = (high - low) * FIT_MARGIN
        now = self.now(metric)
        return low + margin if now < low else high - margin if now > high else None


def adjust(db: Session, user: User, command) -> dict:
    """The recipe after the steps: new amounts, one per line (null = unchanged), its new
    numbers, and what each step did."""
    session = _Session(db, user, command)
    for step in command.steps:
        session.problems = []  # only the latest fit's leftovers still matter
        if step.metric == "fit":
            session.fit(step.style)
        else:
            session.move(step.metric, step.value)
    after = session.command
    return {
        "amounts": [
            None if new.amount == old.amount else str(new.amount)
            for old, new in zip(command.ingredients, after.ingredients, strict=True)
        ],
        "apparent_attenuation": str(after.apparent_attenuation),
        "mash_temperature_c": None
        if after.mash_temperature_c is None
        else str(after.mash_temperature_c),
        "outputs": session.view["outputs"],
        "changes": session.changes,
        "problems": list(dict.fromkeys(session.problems)),
    }
