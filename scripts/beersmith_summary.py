"""Summarize an unzipped BeerSmith backup without changing anything.

Usage: PYTHONPATH=packages python scripts/beersmith_summary.py <backup folder>
"""

import sys
from collections import Counter
from pathlib import Path

from importers.beersmith import load_equipment, load_recipes


def main(folder: str) -> None:
    backup = Path(folder)
    recipes = load_recipes(backup / "Recipe.bsmx")
    equipment = load_equipment(backup / "Equipment.bsmx")
    dates = sorted(r.brew_date for r in recipes if r.brew_date)
    print(f"Recipes: {len(recipes)}")
    print(f"Brew dates: {dates[0] if dates else '-'} to {dates[-1] if dates else '-'}")
    print("Folders:")
    for name, count in Counter(r.folder or "(top level)" for r in recipes).most_common():
        print(f"  {name}: {count}")
    print("Top styles:")
    for name, count in Counter(r.style_name or "(none)" for r in recipes).most_common(10):
        print(f"  {name}: {count}")
    print(f"With measured OG: {sum(1 for r in recipes if r.measured.og)}")
    print(f"With measured FG: {sum(1 for r in recipes if r.measured.fg)}")
    print(f"With notes: {sum(1 for r in recipes if r.notes)}")
    print(f"Equipment profiles: {len(equipment)}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
