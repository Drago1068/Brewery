"""Read BeerSmith 3 data files (.bsmx) from a BeerSmith backup.

BeerSmith stores everything in US units: volumes in fluid ounces, grain and hop
weights in ounces, temperatures in Fahrenheit. This module converts volumes to
gallons and grain to pounds, keeps hops in ounces and temperatures in
Fahrenheit, and returns plain dataclasses. It does not write to the database.

Measured brew-day values are only returned when BeerSmith marks them as entered
(the matching ``*_SET`` flag is 1). Unset fields hold BeerSmith's estimate,
which must not be mistaken for a measurement.

Enumerated codes (hop use, grain type and so on) are mapped where the meaning
is known and the raw code is always kept beside the label.
"""

from __future__ import annotations

import html.entities
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

FL_OZ_PER_GALLON = Decimal("128")
OZ_PER_POUND = Decimal("16")

HOP_USE = {"0": "boil", "1": "dry_hop", "2": "mash", "3": "first_wort", "4": "aroma"}
HOP_FORM = {"0": "pellet", "1": "plug", "2": "leaf"}
GRAIN_TYPE = {"0": "grain", "1": "extract", "2": "sugar", "3": "adjunct", "4": "dry_extract"}
MISC_USE = {
    "0": "boil",
    "1": "mash",
    "2": "primary",
    "3": "secondary",
    "4": "bottling",
    "5": "sparge",
}

# BeerSmith's misc-ingredient unit codes, inferred from a real library: salts in
# grams (1), Whirlfloc in items (13), nutrient in teaspoons (6), lactic acid in
# ounces (2) or ml (5). Unknown codes map to None and keep their raw code.
MISC_UNITS = {
    "0": "mg",
    "1": "g",
    "2": "oz",
    "3": "lb",
    "4": "kg",
    "5": "ml",
    "6": "tsp",
    "7": "tbsp",
    "8": "cup",
    "9": "pt",
    "10": "qt",
    "11": "l",
    "12": "gal",
    "13": "items",
}

_XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}
_ENTITY = re.compile(r"&([A-Za-z][A-Za-z0-9]*);")
# Control characters XML forbids (BeerSmith's library has a stray vertical tab).
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _fix_entities(text: str) -> str:
    """BeerSmith writes HTML entities such as &rsquo; that XML does not define."""

    def repl(match: re.Match[str]) -> str:
        name = match.group(1)
        if name in _XML_ENTITIES:
            return match.group(0)
        codepoint = html.entities.name2codepoint.get(name)
        return f"&#{codepoint};" if codepoint else f"&amp;{name};"

    return _ENTITY.sub(repl, text)


def parse_bsmx(text: str) -> ET.Element:
    """Parse the text of a .bsmx file into an element tree under a synthetic root."""
    text = _CONTROL.sub(" ", re.sub(r"^\s*<\?xml[^>]*\?>", "", text))
    # A folder export names its root after the folder (e.g. <10G-Recipes>); XML tags
    # can't start with a digit, so prefix one.
    text = re.sub(r"<(/?)(?=\d)", r"<\1_", text)
    return ET.fromstring(f"<bsmx>{_fix_entities(text)}</bsmx>")


def read_bsmx(path: str | Path) -> ET.Element:
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    return parse_bsmx(text)


def _text(el: ET.Element, tag: str) -> str | None:
    child = el.find(tag)
    if child is None or child.text is None:
        return None
    value = child.text.strip()
    return value or None


def _dec(el: ET.Element, tag: str) -> Decimal | None:
    value = _text(el, tag)
    if value is None:
        return None
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _gal(value: Decimal | None) -> Decimal | None:
    return None if value is None else value / FL_OZ_PER_GALLON


def _measured(el: ET.Element, tag: str) -> Decimal | None:
    if _text(el, f"{tag}_SET") != "1":
        return None
    return _dec(el, tag)


@dataclass(frozen=True)
class Fermentable:
    name: str
    amount_lb: Decimal | None
    color_lovibond: Decimal | None
    yield_pct: Decimal | None
    type: str
    type_code: str | None


@dataclass(frozen=True)
class Hop:
    name: str
    alpha_pct: Decimal | None
    amount_oz: Decimal | None
    use: str
    use_code: str | None
    time_min: Decimal | None
    dry_hop_days: Decimal | None
    form: str
    whirlpool_temp_f: Decimal | None
    # BeerSmith's own IBU for this addition, as last calculated in BeerSmith.
    ibu_contribution: Decimal | None = None


@dataclass(frozen=True)
class Yeast:
    name: str
    amount: Decimal | None
    lab: str | None
    product_id: str | None
    min_attenuation_pct: Decimal | None
    max_attenuation_pct: Decimal | None


@dataclass(frozen=True)
class Misc:
    name: str
    amount: Decimal | None
    units: str | None
    units_code: str | None
    use: str
    use_code: str | None


@dataclass(frozen=True)
class Water:
    name: str
    amount_gal: Decimal | None
    calcium_ppm: Decimal | None
    magnesium_ppm: Decimal | None
    sodium_ppm: Decimal | None
    sulfate_ppm: Decimal | None
    chloride_ppm: Decimal | None
    bicarbonate_ppm: Decimal | None


@dataclass(frozen=True)
class MashStep:
    name: str
    temp_f: Decimal | None
    time_min: Decimal | None


@dataclass(frozen=True)
class Measured:
    """Values the brewer actually entered in BeerSmith's Session tab."""

    mash_gravity: Decimal | None = None
    pre_boil_gravity: Decimal | None = None
    pre_boil_volume_gal: Decimal | None = None
    og: Decimal | None = None
    fermenter_volume_gal: Decimal | None = None
    fg: Decimal | None = None
    final_volume_gal: Decimal | None = None
    mash_ph: Decimal | None = None

    def any(self) -> bool:
        return any(value is not None for value in vars(self).values())


@dataclass(frozen=True)
class EquipmentProfile:
    name: str
    batch_volume_gal: Decimal | None
    boil_volume_gal: Decimal | None
    boil_time_min: Decimal | None
    boil_off_gal_per_hr: Decimal | None
    trub_loss_gal: Decimal | None
    fermenter_loss_gal: Decimal | None
    mash_tun_deadspace_gal: Decimal | None
    efficiency_pct: Decimal | None
    hop_utilization_pct: Decimal | None
    whirlpool_time_min: Decimal | None = None
    cooling_pct_per_hr: Decimal | None = None


@dataclass(frozen=True)
class FermentationStage:
    name: str
    days: Decimal | None
    temp_f: Decimal | None
    end_temp_f: Decimal | None


@dataclass(frozen=True)
class Fermentation:
    """BeerSmith age (fermentation) profile: primary, then optional secondary,
    tertiary and bulk stages (F_A_TYPE = stages - 1), then conditioning."""

    name: str | None
    stages: list[FermentationStage]


@dataclass(frozen=True)
class Carbonation:
    name: str | None
    method: str  # "bottle", "keg" or "keg_primed"
    primer: str | None
    temp_f: Decimal | None


@dataclass(frozen=True)
class Starter:
    use_starter: bool
    size_liters: Decimal | None
    gravity: Decimal | None
    stir_plate: bool
    yeast_form: str  # "liquid" or "dry"
    cells_billion: Decimal | None
    package_date: str | None
    packs: Decimal | None = None


@dataclass(frozen=True)
class Recipe:
    name: str
    source_id: str | None
    folder: str | None
    brewer: str | None
    brew_date: str | None
    style_name: str | None
    style_category: str | None
    style_guide: str | None
    equipment: EquipmentProfile | None
    target_og: Decimal | None
    target_mash_ph: Decimal | None
    carbonation_vols: Decimal | None
    rating: Decimal | None
    notes: str | None
    mash_profile: str | None
    mash_steps: list[MashStep] = field(default_factory=list)
    fermentables: list[Fermentable] = field(default_factory=list)
    hops: list[Hop] = field(default_factory=list)
    yeasts: list[Yeast] = field(default_factory=list)
    miscs: list[Misc] = field(default_factory=list)
    waters: list[Water] = field(default_factory=list)
    measured: Measured = field(default_factory=Measured)
    fermentation: Fermentation | None = None
    carbonation: Carbonation | None = None
    starter: Starter | None = None
    target_water: Water | None = None


def _equipment(el: ET.Element) -> EquipmentProfile | None:
    name = _text(el, "F_E_NAME")
    if name is None:
        return None
    return EquipmentProfile(
        name=name,
        batch_volume_gal=_gal(_dec(el, "F_E_BATCH_VOL")),
        boil_volume_gal=_gal(_dec(el, "F_E_BOIL_VOL")),
        boil_time_min=_dec(el, "F_E_BOIL_TIME"),
        boil_off_gal_per_hr=_gal(_dec(el, "F_E_BOIL_OFF")),
        trub_loss_gal=_gal(_dec(el, "F_E_TRUB_LOSS")),
        fermenter_loss_gal=_gal(_dec(el, "F_E_FERMENTER_LOSS")),
        mash_tun_deadspace_gal=_gal(_dec(el, "F_E_TUN_DEADSPACE")),
        efficiency_pct=_dec(el, "F_E_EFFICIENCY"),
        hop_utilization_pct=_dec(el, "F_E_HOP_UTIL"),
        whirlpool_time_min=_dec(el, "F_E_WHIRLPOOL_TIME"),
        cooling_pct_per_hr=_dec(el, "F_E_COOL_PCT"),
    )


CARBONATION_METHOD = {"0": "bottle", "1": "keg", "2": "keg_primed"}
STAGES = (("Primary", "PRIM"), ("Secondary", "SEC"), ("Tertiary", "TERT"), ("Bulk aging", "BULK"))
LITERS_PER_FL_OZ = Decimal("0.0295735295625")


def _fermentation(el: ET.Element) -> Fermentation | None:
    if el.find("F_A_PRIM_DAYS") is None:
        return None
    try:
        count = int(_dec(el, "F_A_TYPE") or 0) + 1
    except (TypeError, ValueError):
        count = 1
    stages = []
    for name, key in STAGES[: max(1, min(count, 4))]:
        temp = _dec(el, f"F_A_{key}_TEMP")
        end = _dec(el, f"F_A_{key}_END_TEMP")
        stages.append(
            FermentationStage(name, _dec(el, f"F_A_{key}_DAYS"), temp, end if end != temp else None)
        )
    age = _dec(el, "F_A_AGE")
    if age:
        temp = _dec(el, "F_A_AGE_TEMP")
        end = _dec(el, "F_A_END_AGE_TEMP")
        stages.append(FermentationStage("Conditioning", age, temp, end if end != temp else None))
    return Fermentation(_text(el, "F_A_NAME"), stages)


def _carbonation(el: ET.Element) -> Carbonation | None:
    if el.find("F_C_TYPE") is None:
        return None
    primer = _text(el, "F_C_PRIMER_NAME")
    return Carbonation(
        name=_text(el, "F_C_NAME"),
        method=CARBONATION_METHOD.get(_text(el, "F_C_TYPE") or "", "bottle"),
        primer=None if primer in (None, "None", "Forced Carbonation") else primer,
        temp_f=_dec(el, "F_C_TEMPERATURE"),
    )


def _starter(rec: ET.Element) -> Starter | None:
    yeast = next(iter(rec.iter("Yeast")), None)
    size = _dec(rec, "F_R_STARTER_SIZE")
    if yeast is None and not size:
        return None
    return Starter(
        use_starter=bool(size) or _text(rec, "F_R_INCLUDE_STARTER") == "1",
        size_liters=(size * LITERS_PER_FL_OZ) if size else None,
        gravity=_dec(rec, "F_R_STARTER_OG"),
        stir_plate=_text(rec, "F_R_STIR_PLATE") == "1",
        yeast_form="dry" if yeast is not None and _text(yeast, "F_Y_FORM") == "1" else "liquid",
        cells_billion=_dec(yeast, "F_Y_CELLS") if yeast is not None else None,
        package_date=_text(yeast, "F_Y_PKG_DATE") if yeast is not None else None,
        packs=_dec(yeast, "F_Y_AMOUNT") if yeast is not None else None,
    )


def _target_water(rec: ET.Element) -> Water | None:
    ions = {
        key: _dec(rec, f"F_R_TGT_{tag}")
        for key, tag in (
            ("calcium_ppm", "CA"),
            ("magnesium_ppm", "MG"),
            ("sodium_ppm", "NA"),
            ("sulfate_ppm", "SO4"),
            ("chloride_ppm", "CL"),
            ("bicarbonate_ppm", "HCO3"),
        )
    }
    if not any(ions.values()):
        return None
    return Water(name=_text(rec, "F_R_TARGET_WATER") or "Target", amount_gal=None, **ions)


def _find_holder(rec: ET.Element, tag: str) -> ET.Element:
    """Return the element that directly holds ``tag`` inside a recipe (or the recipe)."""
    if rec.find(tag) is not None:
        return rec
    for el in rec.iter():
        if el.find(tag) is not None:
            return el
    return rec


def _recipe(rec: ET.Element, folder: str | None) -> Recipe:
    equipment_el = _find_holder(rec, "F_E_NAME")
    style_el = _find_holder(rec, "F_S_NAME")
    mash_el = _find_holder(rec, "F_MH_NAME")
    amount = lambda el: _dec(el, "F_G_AMOUNT")  # noqa: E731
    return Recipe(
        name=_text(rec, "F_R_NAME") or "",
        source_id=_text(rec, "_PERMID_"),
        folder=folder,
        brewer=_text(rec, "F_R_BREWER"),
        brew_date=_text(rec, "F_R_DATE"),
        style_name=_text(style_el, "F_S_NAME"),
        style_category=_text(style_el, "F_S_CATEGORY"),
        style_guide=_text(style_el, "F_S_GUIDE"),
        equipment=_equipment(equipment_el),
        target_og=_dec(rec, "F_R_DESIRED_OG"),
        target_mash_ph=_dec(rec, "F_R_TARGET_PH"),
        carbonation_vols=_dec(rec, "F_R_CARB_VOLS"),
        rating=_dec(rec, "F_R_RATING"),
        notes=_text(rec, "F_R_NOTES"),
        mash_profile=_text(mash_el, "F_MH_NAME"),
        mash_steps=[
            MashStep(
                name=_text(s, "F_MS_NAME") or "",
                temp_f=_dec(s, "F_MS_STEP_TEMP"),
                time_min=_dec(s, "F_MS_STEP_TIME"),
            )
            for s in rec.iter("MashStep")
        ],
        fermentables=[
            Fermentable(
                name=_text(g, "F_G_NAME") or "",
                amount_lb=None if amount(g) is None else amount(g) / OZ_PER_POUND,
                color_lovibond=_dec(g, "F_G_COLOR"),
                yield_pct=_dec(g, "F_G_YIELD"),
                type=GRAIN_TYPE.get(_text(g, "F_G_TYPE") or "", "unknown"),
                type_code=_text(g, "F_G_TYPE"),
            )
            for g in rec.iter("Grain")
        ],
        hops=[
            Hop(
                name=_text(h, "F_H_NAME") or "",
                alpha_pct=_dec(h, "F_H_ALPHA"),
                amount_oz=_dec(h, "F_H_AMOUNT"),
                use=HOP_USE.get(_text(h, "F_H_USE") or "", "unknown"),
                use_code=_text(h, "F_H_USE"),
                time_min=_dec(h, "F_H_BOIL_TIME"),
                dry_hop_days=(_dec(h, "F_H_DRY_HOP_TIME") if _text(h, "F_H_USE") == "1" else None),
                form=HOP_FORM.get(_text(h, "F_H_FORM") or "", "unknown"),
                whirlpool_temp_f=(
                    _dec(h, "F_H_WHIRLPOOL_TEMP") if _text(h, "F_H_USE") == "4" else None
                ),
                ibu_contribution=_dec(h, "F_H_IBU_CONTRIB"),
            )
            for h in rec.iter("Hops")
        ],
        yeasts=[
            Yeast(
                name=(_text(y, "F_Y_NAME") or "").strip(),
                amount=_dec(y, "F_Y_AMOUNT"),
                lab=_text(y, "F_Y_LAB"),
                product_id=_text(y, "F_Y_PRODUCT_ID"),
                min_attenuation_pct=_dec(y, "F_Y_MIN_ATTENUATION"),
                max_attenuation_pct=_dec(y, "F_Y_MAX_ATTENUATION"),
            )
            for y in rec.iter("Yeast")
        ],
        miscs=[
            Misc(
                name=_text(m, "F_M_NAME") or "",
                amount=_dec(m, "F_M_AMOUNT"),
                units=MISC_UNITS.get(_text(m, "F_M_UNITS") or ""),
                units_code=_text(m, "F_M_UNITS"),
                use=MISC_USE.get(_text(m, "F_M_USE") or "", "unknown"),
                use_code=_text(m, "F_M_USE"),
            )
            for m in rec.iter("Misc")
        ],
        waters=[
            Water(
                name=_text(w, "F_W_NAME") or "",
                amount_gal=_gal(_dec(w, "F_W_AMOUNT")),
                calcium_ppm=_dec(w, "F_W_CALCIUM"),
                magnesium_ppm=_dec(w, "F_W_MAGNESIUM"),
                sodium_ppm=_dec(w, "F_W_SODIUM"),
                sulfate_ppm=_dec(w, "F_W_SULFATE"),
                chloride_ppm=_dec(w, "F_W_CHLORIDE"),
                bicarbonate_ppm=_dec(w, "F_W_BICARB"),
            )
            for w in rec.iter("Water")
        ],
        measured=Measured(
            mash_gravity=_measured(rec, "F_R_OG_MASH_MEASURED"),
            pre_boil_gravity=_measured(rec, "F_R_OG_BOIL_MEASURED"),
            pre_boil_volume_gal=_gal(_measured(rec, "F_R_BOIL_VOL_MEASURED")),
            og=_measured(rec, "F_R_OG_MEASURED"),
            fermenter_volume_gal=_gal(_measured(rec, "F_R_VOLUME_MEASURED")),
            fg=_measured(rec, "F_R_FG_MEASURED"),
            final_volume_gal=_gal(_measured(rec, "F_R_FINAL_VOL_MEASURED")),
            mash_ph=_measured(rec, "F_R_MASH_PH"),
        ),
        fermentation=_fermentation(_find_holder(rec, "F_A_PRIM_DAYS")),
        carbonation=_carbonation(_find_holder(rec, "F_C_TYPE")),
        starter=_starter(rec),
        target_water=_target_water(rec),
    )


def _walk_recipes(el: ET.Element, folder: str | None, out: list[Recipe]) -> None:
    for child in el:
        if child.tag == "Recipe" and child.find("F_R_NAME") is not None:
            out.append(_recipe(child, folder))
        elif child.tag == "Table" or (
            child.tag not in {"Recipe", "Data"}
            and child.find("Data") is not None
            and child.find("Name") is not None
        ):
            # A folder (or a folder exported on its own, rooted at the folder's name).
            _walk_recipes(child, _text(child, "Name") or folder, out)
        elif child.tag in {"Recipe", "Data"}:
            _walk_recipes(child, folder, out)


def recipes_from_tree(root: ET.Element) -> list[Recipe]:
    out: list[Recipe] = []
    _walk_recipes(root, None, out)
    return out


def load_recipes(path: str | Path) -> list[Recipe]:
    """Load every recipe in a BeerSmith ``Recipe.bsmx`` file, with its folder name."""
    return recipes_from_tree(read_bsmx(path))


def load_equipment(path: str | Path) -> list[EquipmentProfile]:
    """Load every profile in a BeerSmith ``Equipment.bsmx`` file."""
    root = read_bsmx(path)
    profiles = []
    for el in root.iter("Equipment"):
        profile = _equipment(el)
        if profile is not None:
            profiles.append(profile)
    return profiles


@dataclass(frozen=True)
class Style:
    """A style's vital-statistics ranges as BeerSmith stores them (colors in SRM)."""

    name: str
    category: str | None
    guide: str | None
    number: str | None
    letter: str | None
    og: tuple[Decimal | None, Decimal | None]
    fg: tuple[Decimal | None, Decimal | None]
    ibu: tuple[Decimal | None, Decimal | None]
    srm: tuple[Decimal | None, Decimal | None]
    abv: tuple[Decimal | None, Decimal | None]
    carbonation: tuple[Decimal | None, Decimal | None]

    @property
    def code(self) -> str | None:
        """BJCP-style code such as 21B (BeerSmith stores the letter as 1 = A)."""
        if not self.number:
            return None
        if self.letter and self.letter.isdigit() and 1 <= int(self.letter) <= 26:
            return f"{self.number}{chr(64 + int(self.letter))}"
        return self.number


def _range(el: ET.Element, name: str) -> tuple[Decimal | None, Decimal | None]:
    return _dec(el, f"F_S_MIN_{name}"), _dec(el, f"F_S_MAX_{name}")


def load_styles(path: str | Path) -> list[Style]:
    """Load every style in a BeerSmith ``Style.bsmx`` file."""
    styles = []
    for el in read_bsmx(path).iter("Style"):
        name = _text(el, "F_S_NAME")
        if not name:
            continue
        styles.append(
            Style(
                name=name,
                category=_text(el, "F_S_CATEGORY"),
                guide=_text(el, "F_S_GUIDE"),
                number=_text(el, "F_S_NUMBER"),
                letter=_text(el, "F_S_LETTER"),
                og=_range(el, "OG"),
                fg=_range(el, "FG"),
                ibu=_range(el, "IBU"),
                srm=_range(el, "COLOR"),
                abv=_range(el, "ABV"),
                carbonation=_range(el, "CARB"),
            )
        )
    return styles
