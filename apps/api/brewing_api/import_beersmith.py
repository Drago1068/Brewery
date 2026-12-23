"""Import a BeerSmith 3 backup folder into the brewing record.

Usage (inside the API container, with the unzipped backup mounted at /backup):

    docker compose run --rm -v "<backup folder>:/backup:ro" api \
        python -m brewing_api.import_beersmith /backup --user brewer

Add --dry-run to see what would be imported without saving anything.
"""

import argparse
import sys
from pathlib import Path

from importers.beersmith import load_recipes, load_styles
from sqlalchemy import select

from brewing_api.application.beersmith_catalog import import_beersmith_catalog
from brewing_api.application.beersmith_import import (
    import_beersmith_recipes,
    import_beersmith_styles,
)
from brewing_api.domain import model_registry  # noqa: F401
from brewing_api.domain.identity.models import User
from brewing_api.platform.database import SessionLocal


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import a BeerSmith 3 backup folder.")
    parser.add_argument("folder", help="Unzipped BeerSmith backup folder (holds Recipe.bsmx)")
    parser.add_argument(
        "--user",
        required=True,
        help='Brewery that will own the recipes: "brewer" is the first one, or use its name',
    )
    parser.add_argument("--dry-run", action="store_true", help="Report only; save nothing")
    parser.add_argument(
        "--no-inventory",
        action="store_true",
        help="Import the ingredient library but not BeerSmith's inventory amounts",
    )
    args = parser.parse_args(argv)

    recipe_file = Path(args.folder) / "Recipe.bsmx"
    if not recipe_file.is_file():
        print(f"No Recipe.bsmx in {args.folder}", file=sys.stderr)
        return 2
    recipes = load_recipes(recipe_file)

    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.username == args.user)) or db.scalar(
            select(User).where(User.brewery_name == args.user)
        )
        if user is None:
            print(f"No brewery named {args.user}", file=sys.stderr)
            return 2
        if args.dry_run:
            db.commit = db.flush  # type: ignore[method-assign]
        report = import_beersmith_recipes(db, user, recipes)
        style_file = Path(args.folder) / "Style.bsmx"
        styles = (
            import_beersmith_styles(db, user, load_styles(style_file))
            if style_file.is_file()
            else 0
        )
        catalog = import_beersmith_catalog(
            db, user, args.folder, with_inventory=not args.no_inventory
        )
        if args.dry_run:
            db.rollback()

    prefix = "Would import" if args.dry_run else "Imported"
    print(f"{prefix} {report.recipes_imported} recipes ({len(recipes)} in the file)")
    print(f"Changed in BeerSmith, saved as a new version: {report.recipes_updated}")
    print(f"Unchanged since last import or duplicate in file: {report.recipes_already_present}")
    print(f"Recipes with brew-day readings: {report.recipes_with_measurements}")
    print(
        "Fermentation, carbonation, starter and water added to earlier imports: "
        f"{report.process_details_added}"
    )
    print(f"New equipment profiles: {report.equipment_created}")
    print(f"New ingredients: {report.ingredients_created}")
    print(f"New style guidelines: {styles}")
    print(
        f"Ingredient library: {catalog.ingredients_created} new ingredients, "
        f"{catalog.ingredients_described} descriptions added"
    )
    print(
        f"Inventory: {catalog.opening_lots} lots in stock, "
        f"worth ${catalog.inventory_value:.2f} at BeerSmith prices"
    )
    print(f"Inventory amounts changed in BeerSmith, counted to match: {catalog.inventory_updated}")
    for warning in catalog.warnings:
        print(f"Note: {warning}")
    for skipped in report.recipes_skipped:
        print(f"Skipped: {skipped}")
    for warning in report.warnings:
        print(f"Warning: {warning}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
