"""Built-in BJCP style ranges, so recipe checks work without importing BeerSmith's
style file. Only the published numeric ranges, names and codes are bundled
(data/bjcp_styles.json, from github.com/beerjson/bjcp-json, MIT); the brewer's own
imported styles still win when present.

Older names (BJCP 2008, AABC, BJCP 2015 provisional) map to the current style so
recipes imported from years of BeerSmith files still find their ranges.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass
from decimal import Decimal
from functools import cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "bjcp_styles.json"
BUILT_IN = "built-in"

# Old or alternate name -> current BJCP name (normalized, see _key).
ALIASES = {
    "trappist single": "belgian single",
    "belgian single": "trappist single",
    "new england ipa": "hazy ipa",
    "hazy ipa": "new england ipa",
    "neipa": "hazy ipa",
    "imperial ipa": "double ipa",
    "german pilsner pils": "german pils",
    "german pilsner": "german pils",
    "bohemian pilsener": "czech premium pale lager",
    "bohemian pilsner": "czech premium pale lager",
    "flanders brown ale oud bruin": "oud bruin",
    "american wheat or rye beer": "american wheat beer",
    "robust porter": "american porter",
    "brown porter": "english porter",
    "premium american lager": "american lager",
    "standard american lager": "american lager",
    "lite american lager": "american light lager",
    "classic american pilsner": "pre prohibition lager",
    "california common beer": "california common",
    "dry stout": "irish stout",
    "foreign extra stout": "foreign extra stout",
    "russian imperial stout": "imperial stout",
    "northern english brown ale": "british brown ale",
    "southern english brown ale": "british brown ale",
    "english barleywine": "english barley wine",
    "english barley wine": "english barleywine",
    "american barleywine": "american barleywine",
    "oktoberfest marzen": "marzen",
    "oktoberfest": "festbier",
    "dusseldorf altbier": "altbier",
    "northern german altbier": "altbier",
    "munich helles": "munich helles",
    "dortmunder export": "german helles exportbier",
    "maibock helles bock": "helles bock",
    "traditional bock": "dunkles bock",
    "weizen weissbier": "weissbier",
    "dunkelweizen": "dunkles weissbier",
    "standard ordinary bitter": "ordinary bitter",
    "special best premium bitter": "best bitter",
    "extra special strong bitter esb": "strong bitter",
    "esb": "strong bitter",
    "scottish light 60": "scottish light",
    "scottish heavy 70": "scottish heavy",
    "scottish export 80": "scottish export",
    "strong scotch ale": "wee heavy",
    "mild": "dark mild",
    "blond ale": "blonde ale",
    "belgian blonde ale": "belgian blond ale",
    "biere de garde": "biere de garde",
    "saison": "saison",
    "kolsch": "kolsch",
    "white ipa": "white ipa",
}


@dataclass(frozen=True)
class BuiltInStyle:
    name: str
    guide: str
    code: str
    category: str
    og_min: Decimal | None
    og_max: Decimal | None
    fg_min: Decimal | None
    fg_max: Decimal | None
    ibu_min: Decimal | None
    ibu_max: Decimal | None
    srm_min: Decimal | None
    srm_max: Decimal | None
    abv_min: Decimal | None
    abv_max: Decimal | None
    carbonation_min: Decimal | None = None
    carbonation_max: Decimal | None = None
    source: str = BUILT_IN


def _key(name: str) -> str:
    """Case, accents and punctuation don't matter: 'Kölsch' == 'kolsch',
    'German Pilsner (Pils)' == 'german pilsner pils'."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join("".join(c if c.isalnum() else " " for c in plain).split())


def _pair(values) -> tuple[Decimal | None, Decimal | None]:
    if not values:
        return None, None
    return Decimal(str(values[0])), Decimal(str(values[1]))


@cache
def all_styles() -> tuple[BuiltInStyle, ...]:
    raw = json.loads(DATA.read_text(encoding="utf-8"))["styles"]
    styles = []
    for row in raw:
        ranges = {}
        for metric in ("og", "fg", "ibu", "srm", "abv"):
            ranges[f"{metric}_min"], ranges[f"{metric}_max"] = _pair(row.get(metric))
        styles.append(
            BuiltInStyle(
                name=row["name"],
                guide=row["guide"],
                code=row["code"],
                category=row["category"],
                **ranges,
            )
        )
    return tuple(styles)


@cache
def _by_key() -> dict[str, list[BuiltInStyle]]:
    index: dict[str, list[BuiltInStyle]] = {}
    for style in all_styles():
        index.setdefault(_key(style.name), []).append(style)
    return index


def find_style(name: str | None, guide: str | None = None) -> BuiltInStyle | None:
    """The built-in style for a recipe's style name: same guide year as the recipe
    when there is one, else the newest (BJCP 2021, then 2015)."""
    if not name:
        return None
    key = _key(name)
    candidates = list(_by_key().get(key, []))
    alias = ALIASES.get(key)
    if alias:
        candidates += _by_key().get(alias, [])
    if not candidates:
        return None
    if guide:
        for style in candidates:
            if style.guide == guide:
                return style
    return max(candidates, key=lambda style: style.guide)


def style_names() -> list[dict]:
    """Current (BJCP 2021) names for the recipe edit picker."""
    return [
        {"name": style.name, "code": style.code, "category": style.category}
        for style in all_styles()
        if style.guide == "BJCP 2021"
    ]
