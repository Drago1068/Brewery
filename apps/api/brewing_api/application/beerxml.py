"""BeerXML 1.0 export and import, the format BeerSmith, Brewfather, Grainfather and
most brewing apps read. Export writes one recipe version; import makes new recipes,
matching ingredients by name and adding the ones the library doesn't have yet."""

import uuid
from decimal import Decimal, InvalidOperation
from xml.etree import ElementTree as ET

from sqlalchemy import select
from sqlalchemy.orm import Session

from brewing_api.application.brewing_core import create_recipe_design, get_recipe_design
from brewing_api.application.errors import DomainError
from brewing_api.application.recipes import get_owned_version
from brewing_api.application.style_library import find_style
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.presentation.phase2_schemas import (
    CarbonationInput,
    FermentationInput,
    FermentationStepInput,
    MashStepInput,
    RecipeCreateRequest,
    RecipeIngredientInput,
)

MAX_BYTES = 5_000_000
MAX_RECIPES = 200
SUCROSE_PPG = Decimal("46.214")

HOP_USE_OUT = {
    "BOIL": "Boil",
    "FIRST_WORT": "First Wort",
    "WHIRLPOOL": "Aroma",
    "DRY_HOP": "Dry Hop",
    "MASH": "Mash",
}
HOP_USE_IN = {
    "boil": "BOIL",
    "first wort": "FIRST_WORT",
    "aroma": "WHIRLPOOL",
    "dry hop": "DRY_HOP",
    "mash": "MASH",
}
MISC_USE_OUT = {
    "BOIL": "Boil",
    "MASH": "Mash",
    "FERMENTATION": "Primary",
    "PACKAGING": "Bottling",
    "WHIRLPOOL": "Boil",
    "DRY_HOP": "Secondary",
}
MISC_USE_IN = {
    "boil": "BOIL",
    "mash": "MASH",
    "primary": "FERMENTATION",
    "secondary": "FERMENTATION",
    "bottling": "PACKAGING",
}


# ---------------------------------------------------------------- export


def _fmt(value, places: int = 4) -> str:
    if value is None or value == "":
        return "0"
    return format(Decimal(str(value)).quantize(Decimal(1).scaleb(-places)).normalize(), "f")


def _add(parent: ET.Element, tag: str, value) -> None:
    ET.SubElement(parent, tag).text = "" if value is None else str(value)


def _style_element(style_name: str | None) -> ET.Element:
    el = ET.Element("STYLE")
    style = find_style(style_name) if style_name else None
    _add(el, "NAME", style_name or "Unspecified")
    _add(el, "VERSION", 1)
    _add(el, "CATEGORY", style.category if style else "")
    code = style.code if style else ""
    _add(el, "CATEGORY_NUMBER", "".join(c for c in code if c.isdigit()))
    _add(el, "STYLE_LETTER", "".join(c for c in code if c.isalpha()))
    _add(el, "STYLE_GUIDE", style.guide if style else "")
    _add(el, "TYPE", "Ale")
    for metric, tag in (("og", "OG"), ("fg", "FG"), ("ibu", "IBU"), ("srm", "COLOR")):
        low = getattr(style, f"{metric}_min", None) if style else None
        high = getattr(style, f"{metric}_max", None) if style else None
        _add(el, f"{tag}_MIN", _fmt(low or 0, 3))
        _add(el, f"{tag}_MAX", _fmt(high or 0, 3))
    return el


def export_beerxml(db: Session, user: User, version_id: uuid.UUID) -> tuple[str, str]:
    """(file name, BeerXML text) for one recipe version."""
    design = get_recipe_design(db, user, version_id)
    version = get_owned_version(db, user, version_id)
    calc = design.get("calculations") or {}
    process = design.get("process") or {}
    equipment = (
        db.get(EquipmentProfile, version.equipment_profile_id)
        if version.equipment_profile_id
        else None
    )
    root = ET.Element("RECIPES")
    recipe = ET.SubElement(root, "RECIPE")
    _add(recipe, "NAME", design["name"])
    _add(recipe, "VERSION", 1)
    _add(recipe, "TYPE", "All Grain")
    _add(recipe, "BREWER", user.brewery_name or user.username)
    batch = design.get("batch_size_liters") or Decimal("0")
    _add(recipe, "BATCH_SIZE", _fmt(batch))
    _add(recipe, "BOIL_SIZE", _fmt(calc.get("pre_boil_liters") or batch))
    _add(recipe, "BOIL_TIME", design.get("boil_duration_minutes") or 60)
    efficiency = equipment.brewhouse_efficiency * 100 if equipment else Decimal("72")
    _add(recipe, "EFFICIENCY", _fmt(efficiency, 1))
    recipe.append(_style_element(design.get("style_name")))

    groups = {
        tag: ET.SubElement(recipe, tag) for tag in ("HOPS", "FERMENTABLES", "MISCS", "YEASTS")
    }
    _add(recipe, "WATERS", None)
    attenuation = Decimal(str(calc.get("apparent_attenuation_assumption") or "0.75")) * 100
    for line in design["ingredients"]:
        item = db.get(Ingredient, line.ingredient_id)
        attrs = item.attributes or {}
        amount = Decimal(str(line.amount))
        if item.category == "HOP":
            el = ET.SubElement(groups["HOPS"], "HOP")
            _add(el, "NAME", item.name)
            _add(el, "VERSION", 1)
            alpha = line.hop_alpha_acid_percent or attrs.get("alpha_acid_percent") or 0
            _add(el, "ALPHA", _fmt(alpha, 2))
            _add(el, "AMOUNT", _fmt(amount / 1000, 6))
            _add(el, "USE", HOP_USE_OUT.get(line.use_stage, "Boil"))
            minutes = line.timing_minutes or 0
            _add(el, "TIME", minutes)
            _add(el, "FORM", str(attrs.get("form") or "pellet").capitalize())
            if line.use_stage == "DRY_HOP" and minutes:
                _add(el, "DISPLAY_TIME", f"{round(minutes / 1440, 1)} days")
        elif item.category in ("FERMENTABLE", "ADJUNCT"):
            el = ET.SubElement(groups["FERMENTABLES"], "FERMENTABLE")
            _add(el, "NAME", item.name)
            _add(el, "VERSION", 1)
            boiled = line.use_stage != "MASH"
            _add(el, "TYPE", "Sugar" if boiled else "Grain")
            _add(el, "AMOUNT", _fmt(amount / 1000, 6))
            ppg = Decimal(str(attrs.get("potential_ppg") or "0"))
            yield_pct = attrs.get("yield_percent") or (ppg * 100 / SUCROSE_PPG)
            _add(el, "YIELD", _fmt(yield_pct, 2))
            _add(el, "COLOR", _fmt(attrs.get("color_lovibond") or 0, 2))
            _add(el, "ADD_AFTER_BOIL", "FALSE")
            if item.manufacturer:
                _add(el, "SUPPLIER", item.manufacturer)
        elif item.category == "YEAST":
            el = ET.SubElement(groups["YEASTS"], "YEAST")
            _add(el, "NAME", item.name)
            _add(el, "VERSION", 1)
            _add(el, "TYPE", "Ale")
            _add(el, "FORM", "Dry" if attrs.get("yeast_form") == "dry" else "Liquid")
            # BeerXML has no "packs"; 0.0 L plus DISPLAY_AMOUNT keeps the count readable.
            _add(el, "AMOUNT", "0.0")
            _add(el, "DISPLAY_AMOUNT", f"{_fmt(amount, 2)} pkg")
            if item.manufacturer:
                _add(el, "LABORATORY", item.manufacturer)
            _add(el, "ATTENUATION", _fmt(attenuation, 1))
        else:
            el = ET.SubElement(groups["MISCS"], "MISC")
            _add(el, "NAME", item.name)
            _add(el, "VERSION", 1)
            _add(el, "TYPE", "Water Agent" if item.category == "WATER_ADDITION" else "Other")
            _add(el, "USE", MISC_USE_OUT.get(line.use_stage, "Boil"))
            _add(el, "TIME", line.timing_minutes or 0)
            if line.unit == "g":
                _add(el, "AMOUNT", _fmt(amount / 1000, 6))
                _add(el, "AMOUNT_IS_WEIGHT", "TRUE")
            elif line.unit == "L":
                _add(el, "AMOUNT", _fmt(amount, 6))
                _add(el, "AMOUNT_IS_WEIGHT", "FALSE")
            else:
                _add(el, "AMOUNT", _fmt(amount, 4))
                _add(el, "AMOUNT_IS_WEIGHT", "FALSE")
                _add(el, "DISPLAY_AMOUNT", f"{_fmt(amount, 2)} items")

    if equipment is not None:
        gear = ET.SubElement(recipe, "EQUIPMENT")
        _add(gear, "NAME", equipment.name)
        _add(gear, "VERSION", 1)
        _add(gear, "BOIL_SIZE", _fmt(calc.get("pre_boil_liters") or batch))
        _add(gear, "BATCH_SIZE", _fmt(equipment.default_batch_liters))
        _add(gear, "EVAP_RATE", _fmt(equipment.boil_off_liters_per_hour, 2))
        _add(gear, "TRUB_CHILLER_LOSS", _fmt(equipment.kettle_loss_liters, 2))
        _add(gear, "LAUTER_DEADSPACE", _fmt(equipment.mash_tun_deadspace_liters, 2))

    mash = ET.SubElement(recipe, "MASH")
    _add(mash, "NAME", "Mash")
    _add(mash, "VERSION", 1)
    _add(mash, "GRAIN_TEMP", "20")
    if (process.get("mash") or {}).get("ph"):
        _add(mash, "PH", process["mash"]["ph"])
    steps = ET.SubElement(mash, "MASH_STEPS")
    for step in (process.get("mash") or {}).get("steps") or []:
        el = ET.SubElement(steps, "MASH_STEP")
        _add(el, "NAME", step["name"])
        _add(el, "VERSION", 1)
        _add(el, "TYPE", "Infusion")
        _add(el, "STEP_TEMP", _fmt(step["temperature_c"], 2))
        _add(el, "STEP_TIME", step.get("minutes") or 0)

    fermentation = process.get("fermentation") or {}
    stages = fermentation.get("steps") or []
    _add(recipe, "FERMENTATION_STAGES", min(len(stages), 3) or 1)
    for prefix, step in zip(("PRIMARY", "SECONDARY", "TERTIARY"), stages, strict=False):
        _add(recipe, f"{prefix}_AGE", _fmt(step["days"], 1))
        _add(recipe, f"{prefix}_TEMP", _fmt(step["temperature_c"], 2))
    carbonation = process.get("carbonation") or {}
    volumes = carbonation.get("volumes") or process.get("target_carbonation_volumes")
    if volumes:
        _add(recipe, "CARBONATION", _fmt(volumes, 2))
        _add(
            recipe, "FORCED_CARBONATION", "TRUE" if carbonation.get("method") == "keg" else "FALSE"
        )
    for key, tag in (("og", "EST_OG"), ("fg_estimate", "EST_FG"), ("ibu_estimate", "IBU")):
        if calc.get(key):
            _add(recipe, tag, _fmt(calc[key], 4 if tag != "IBU" else 1))
    if calc.get("og"):
        _add(recipe, "OG", _fmt(calc["og"], 4))
    if calc.get("fg_estimate"):
        _add(recipe, "FG", _fmt(calc["fg_estimate"], 4))
    if calc.get("color_srm_estimate"):
        _add(recipe, "EST_COLOR", f"{_fmt(calc['color_srm_estimate'], 1)} SRM")
    if calc.get("abv_percent_estimate"):
        _add(recipe, "EST_ABV", f"{_fmt(calc['abv_percent_estimate'], 1)} %")
    if design.get("notes"):
        _add(recipe, "NOTES", design["notes"])

    ET.indent(root)
    text = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"
    safe = "".join(c if c.isalnum() or c in " -_" else "_" for c in design["name"]).strip()
    return f"{safe or 'recipe'} v{design['version_number']}.xml", text


# ---------------------------------------------------------------- import


def _text(el: ET.Element | None, tag: str) -> str | None:
    if el is None:
        return None
    child = el.find(tag)
    if child is None or child.text is None:
        return None
    return child.text.strip() or None


def _num(el: ET.Element | None, tag: str) -> Decimal | None:
    value = _text(el, tag)
    if value is None:
        return None
    try:
        number = Decimal(value.split()[0].replace(",", "."))
    except (InvalidOperation, IndexError):
        return None
    return number if number.is_finite() else None


def _parse(xml_text: str) -> ET.Element:
    if len(xml_text.encode("utf-8", "ignore")) > MAX_BYTES:
        raise DomainError("That file is too big for a BeerXML recipe file (5 MB limit).")
    if "<!DOCTYPE" in xml_text or "<!ENTITY" in xml_text:
        raise DomainError("This BeerXML file declares a DOCTYPE or entities, which isn't allowed.")
    try:
        root = ET.fromstring(xml_text.lstrip("\ufeff"))
    except ET.ParseError as error:
        raise DomainError(f"Not a readable BeerXML file: {error}") from error
    return root


def _recipes(root: ET.Element) -> list[ET.Element]:
    if root.tag.upper() == "RECIPE":
        return [root]
    return [el for el in root.iter() if el.tag.upper() == "RECIPE"]


class _Library:
    """The brewer's ingredients by (category, lower-case name); adds missing ones."""

    def __init__(self, db: Session, user: User):
        self.db, self.user = db, user
        self.by_key: dict[tuple[str, str], Ingredient] = {}
        for item in db.scalars(select(Ingredient).where(Ingredient.owner_id == user.id)):
            self.by_key.setdefault((item.category, item.name.strip().lower()), item)
        self.created = 0

    def get(self, categories: tuple[str, ...], name: str, unit: str, make) -> Ingredient:
        for category in categories:
            found = self.by_key.get((category, name.strip().lower()))
            if found is not None and found.canonical_unit == unit:
                return found
        category, manufacturer, attributes = make()
        item = Ingredient(
            owner_id=self.user.id,
            name=name.strip()[:180],
            category=category,
            manufacturer=manufacturer,
            canonical_unit=unit,
            attributes=attributes,
            notes="Added by BeerXML import",
        )
        self.db.add(item)
        self.db.flush()
        self.by_key[(category, item.name.lower())] = item
        self.created += 1
        return item


def _line(item: Ingredient, amount: Decimal, stage: str, minutes=None, alpha=None) -> dict:
    return RecipeIngredientInput(
        ingredient_id=item.id,
        amount=amount.quantize(Decimal("0.0001")),
        unit=item.canonical_unit,
        use_stage=stage,
        timing_minutes=None if minutes is None else int(minutes),
        hop_alpha_acid_percent=alpha,
    )


def _recipe_command(el: ET.Element, library: _Library, equipment: EquipmentProfile) -> dict:
    name = (_text(el, "NAME") or "Imported recipe")[:160]
    lines = []
    attenuation = None
    for f in el.iterfind("FERMENTABLES/FERMENTABLE"):
        amount = (_num(f, "AMOUNT") or Decimal("0")) * 1000
        fname = _text(f, "NAME")
        if not fname or amount <= 0:
            continue
        yield_pct = _num(f, "YIELD") or Decimal("75")
        ppg = (yield_pct * SUCROSE_PPG / 100).quantize(Decimal("0.01"))
        color = _num(f, "COLOR") or Decimal("0")

        def make(ppg=ppg, color=color, yield_pct=yield_pct, f=f):
            category = "FERMENTABLE" if Decimal("1") <= ppg <= Decimal("60") else "ADJUNCT"
            attributes = {"color_lovibond": str(color), "yield_percent": str(yield_pct)}
            if category == "FERMENTABLE":
                attributes["potential_ppg"] = str(ppg)
            return category, _text(f, "SUPPLIER"), attributes

        item = library.get(("FERMENTABLE", "ADJUNCT"), fname, "g", make)
        kind = (_text(f, "TYPE") or "grain").lower()
        stage = "MASH" if kind in ("grain", "adjunct") else "BOIL"
        lines.append(_line(item, amount, stage, 0 if stage == "BOIL" else None))
    for h in el.iterfind("HOPS/HOP"):
        amount = (_num(h, "AMOUNT") or Decimal("0")) * 1000
        hname = _text(h, "NAME")
        if not hname or amount <= 0:
            continue
        alpha = _num(h, "ALPHA") or Decimal("0")
        form = (_text(h, "FORM") or "pellet").lower()

        def make(alpha=alpha, form=form):
            return "HOP", None, {"alpha_acid_percent": str(alpha), "form": form}

        item = library.get(("HOP",), hname, "g", make)
        stage = HOP_USE_IN.get((_text(h, "USE") or "boil").lower(), "BOIL")
        minutes = _num(h, "TIME") or Decimal("0")
        lines.append(_line(item, amount, stage, min(minutes, Decimal("10080")), alpha))
    for y in el.iterfind("YEASTS/YEAST"):
        yname = _text(y, "NAME")
        if not yname:
            continue
        lab = _text(y, "LABORATORY")
        att = _num(y, "ATTENUATION")
        if att and Decimal("30") <= att <= Decimal("100"):
            attenuation = att / 100

        def make(att=att, lab=lab):
            attributes = {}
            if att:
                attributes = {
                    "min_attenuation_percent": str(att),
                    "max_attenuation_percent": str(att),
                }
            return "YEAST", lab, attributes

        item = library.get(("YEAST",), yname, "each", make)
        display = _text(y, "DISPLAY_AMOUNT") or ""
        packs = _num(y, "DISPLAY_AMOUNT") if "pkg" in display.lower() else None
        lines.append(_line(item, packs if packs and packs > 0 else Decimal("1"), "FERMENTATION"))
    for m in el.iterfind("MISCS/MISC"):
        mname = _text(m, "NAME")
        amount = _num(m, "AMOUNT") or Decimal("0")
        if not mname or amount <= 0:
            continue
        weight = (_text(m, "AMOUNT_IS_WEIGHT") or "").upper() == "TRUE"
        display = (_text(m, "DISPLAY_AMOUNT") or "").lower()
        if weight:
            unit, amount = "g", amount * 1000
        elif "item" in display or "each" in display or "tablet" in display:
            unit = "each"
        else:
            unit = "L"
        kind = (_text(m, "TYPE") or "").lower()

        def make(kind=kind):
            return ("WATER_ADDITION" if kind == "water agent" else "MISCELLANEOUS"), None, {}

        item = library.get(("WATER_ADDITION", "MISCELLANEOUS"), mname, unit, make)
        stage = MISC_USE_IN.get((_text(m, "USE") or "boil").lower(), "MISCELLANEOUS")
        minutes = _num(m, "TIME")
        timed = stage in ("BOIL", "MASH", "FERMENTATION")
        lines.append(
            _line(
                item,
                amount,
                stage,
                min(minutes, Decimal("10080"))
                if timed and minutes
                else (0 if stage == "BOIL" else None),
            )
        )
    if not lines:
        raise DomainError(f"{name}: no ingredients in the file.")

    mash_steps = []
    for step in el.iterfind("MASH/MASH_STEPS/MASH_STEP"):
        temp = _num(step, "STEP_TEMP")
        if temp is None or not Decimal("0") <= temp <= Decimal("100"):
            continue
        minutes = int(min(_num(step, "STEP_TIME") or Decimal("0"), Decimal("600")))
        mash_steps.append(
            MashStepInput(
                name=(_text(step, "NAME") or "Mash step")[:160], temperature_c=temp, minutes=minutes
            )
        )
    stages = []
    for prefix, label in (
        ("PRIMARY", "Primary"),
        ("SECONDARY", "Secondary"),
        ("TERTIARY", "Tertiary"),
    ):
        days, temp = _num(el, f"{prefix}_AGE"), _num(el, f"{prefix}_TEMP")
        if days and days > 0 and temp is not None:
            stages.append(FermentationStepInput(name=label, days=days, temperature_c=temp))
    volumes = _num(el, "CARBONATION")
    forced = (_text(el, "FORCED_CARBONATION") or "").upper() == "TRUE"
    style = el.find("STYLE")
    batch = _num(el, "BATCH_SIZE") or equipment.default_batch_liters
    boil = int(min(_num(el, "BOIL_TIME") or Decimal("60"), Decimal("360")))
    return {
        "name": name,
        "equipment_profile_id": equipment.id,
        "batch_size_liters": batch,
        "style_name": (_text(style, "NAME") or None),
        "boil_duration_minutes": boil,
        "apparent_attenuation": attenuation or Decimal("0.75"),
        "ingredients": lines,
        "notes": (_text(el, "NOTES") or None),
        "mash_steps": mash_steps or None,
        "fermentation": FermentationInput(profile="From BeerXML", steps=stages) if stages else None,
        "carbonation": CarbonationInput(
            method="keg" if forced else "bottle",
            volumes=volumes,
            temperature_c=Decimal("4") if forced else Decimal("20"),
            primer=None if forced else "corn_sugar",
        )
        if volumes and Decimal("0") < volumes <= Decimal("6")
        else None,
    }


def import_beerxml(db: Session, user: User, xml_text: str, equipment_id: uuid.UUID | None) -> dict:
    root = _parse(xml_text)
    recipes = _recipes(root)
    if not recipes:
        raise DomainError("No <RECIPE> found. Export the recipe as BeerXML and try again.")
    if len(recipes) > MAX_RECIPES:
        raise DomainError(
            f"This file has {len(recipes)} recipes; import at most {MAX_RECIPES} at a time."
        )
    query = select(EquipmentProfile).where(EquipmentProfile.owner_id == user.id)
    if equipment_id:
        query = query.where(EquipmentProfile.id == equipment_id)
    profiles = list(
        db.scalars(query.order_by(EquipmentProfile.is_default.desc(), EquipmentProfile.created_at))
    )
    if not profiles:
        raise DomainError("Add an equipment profile first (Settings > Equipment).")
    by_name = {profile.name.strip().lower(): profile for profile in profiles}
    library = _Library(db, user)
    created, skipped = [], []
    used: set[str] = set()
    for el in recipes:
        name = _text(el, "NAME") or "Imported recipe"
        # The recipe's own equipment when the brewer has a profile by that name, else default.
        named = (_text(el.find("EQUIPMENT"), "NAME") or "").strip().lower()
        equipment = profiles[0] if equipment_id else by_name.get(named, profiles[0])
        try:
            fields = _recipe_command(el, library, equipment)
            fields = {k: v for k, v in fields.items() if v is not None}
            command = RecipeCreateRequest(**fields)
        except (DomainError, ValueError) as error:
            skipped.append({"name": name, "reason": str(error).splitlines()[0][:300]})
            continue
        savepoint = db.begin_nested()
        try:
            design = create_recipe_design(db, user, command)
        except DomainError as error:
            savepoint.rollback()
            skipped.append({"name": name, "reason": str(error)[:300]})
            continue
        created.append({"name": design["name"], "version_id": design["version_id"]})
        used.add(equipment.name)
    db.commit()
    return {
        "created": created,
        "skipped": skipped,
        "ingredients_added": library.created,
        "equipment": ", ".join(sorted(used)) or profiles[0].name,
    }
