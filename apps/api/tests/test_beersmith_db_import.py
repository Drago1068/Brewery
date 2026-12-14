from decimal import Decimal
from pathlib import Path

import pytest
from importers.beersmith import load_recipes
from sqlalchemy import func, select

from brewing_api.application.beersmith_import import import_beersmith_recipes
from brewing_api.domain.audit.models import AuditEvent
from brewing_api.domain.equipment.models import EquipmentProfile
from brewing_api.domain.identity.models import User
from brewing_api.domain.ingredients.models import Ingredient
from brewing_api.domain.recipes.models import (
    Recipe,
    RecipeIngredient,
    RecipeProcessStep,
    RecipeVersion,
)
from brewing_api.import_beersmith import main
from brewing_api.platform.database import SessionLocal

SAMPLE = Path(__file__).parent / "fixtures" / "beersmith_sample.bsmx"


@pytest.fixture
def db_user():
    with SessionLocal() as db:
        user = User(username="importer", password_hash="not-used", is_active=True)
        db.add(user)
        db.commit()
        yield db, user


def _version(db, name):
    return db.scalar(
        select(RecipeVersion)
        .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
        .where(Recipe.name == name)
    )


def test_import_creates_recipe_version_with_lines_and_steps(db_user):
    db, user = db_user
    report = import_beersmith_recipes(db, user, load_recipes(SAMPLE))
    assert report.recipes_imported == 1
    assert report.recipes_skipped == ["Unfiled Blonde (no ingredients)"]
    assert report.equipment_created == 1
    assert report.recipes_with_measurements == 1

    version = _version(db, "Sample’s Hazy IPA")
    assert version.version_number == 1
    assert version.target_mash_temperature == Decimal("154.00")
    assert version.mash_temperature_unit == "degF"
    assert version.planned_mash_duration_minutes == 70
    assert version.boil_duration_minutes == 60
    assert version.target_og == Decimal("1.0650")
    assert version.style_name == "New England IPA"
    assert version.batch_size_liters == Decimal("41.640")
    assert version.model_versions == {"source": "beersmith3-import-v1"}
    assert version.calculation_outputs is None

    source = version.calculation_inputs
    assert source["source"] == "beersmith3"
    assert source["source_id"] == "permid:2"
    assert source["folder"] == "Brewed Beers"
    assert source["brew_date"] == "2022-05-26"
    assert source["measured"] == {
        "og": "1.064",
        "fg": "1.012",
        "fermenter_volume_gal": "11",
        "mash_ph": "5.3",
    }

    lines = list(
        db.scalars(select(RecipeIngredient).where(RecipeIngredient.recipe_version_id == version.id))
    )
    by_stage = {(line.use_stage, line.unit): line for line in lines}
    assert len(lines) == 7
    assert by_stage[("BOIL", "g")].timing_minutes in (60, None)
    dry = by_stage[("DRY_HOP", "g")]
    assert dry.timing_minutes == 3 * 1440
    assert dry.amount == Decimal("170.0971")
    whirlpool = by_stage[("WHIRLPOOL", "g")]
    assert "whirlpool 180 F" in whirlpool.notes
    assert by_stage[("FERMENTATION", "each")].amount == Decimal("1.0000")

    steps = list(
        db.scalars(
            select(RecipeProcessStep)
            .where(RecipeProcessStep.recipe_version_id == version.id)
            .order_by(RecipeProcessStep.sequence)
        )
    )
    assert [(s.step_type, s.name) for s in steps] == [
        ("MASH", "Saccharification"),
        ("MASH", "Mash Out"),
        ("BOIL", "Boil"),
    ]
    assert steps[0].temperature_c == Decimal("67.778")

    equipment = db.scalar(select(EquipmentProfile).where(EquipmentProfile.name == "Sample 10 Gal"))
    assert equipment.default_batch_liters == Decimal("41.640")
    assert equipment.brewhouse_efficiency == Decimal("0.72000")
    assert equipment.boil_off_liters_per_hour == Decimal("2.839")
    assert version.equipment_profile_id == equipment.id

    categories = {i.name: i.category for i in db.scalars(select(Ingredient))}
    assert categories["Pale Malt (2 Row) US"] == "FERMENTABLE"
    assert categories["Calcium Chloride"] == "WATER_ADDITION"
    assert categories["Wyeast Labs 1318 London Ale III"] == "YEAST"
    pale = db.scalar(select(Ingredient).where(Ingredient.name == "Pale Malt (2 Row) US"))
    assert pale.attributes["potential_ppg"] == "36.51"


def test_reimport_adds_nothing(db_user):
    db, user = db_user
    recipes = load_recipes(SAMPLE)
    import_beersmith_recipes(db, user, recipes)
    again = import_beersmith_recipes(db, user, recipes)
    assert again.recipes_imported == 0
    assert again.recipes_already_present == 1
    assert again.ingredients_created == 0
    assert db.scalar(select(func.count()).select_from(Recipe)) == 1
    assert (
        db.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(AuditEvent.action == "BEERSMITH_IMPORT_COMPLETED")
        )
        == 2
    )


def test_command_dry_run_saves_nothing(tmp_path, db_user, capsys):
    db, _user = db_user
    (tmp_path / "Recipe.bsmx").write_bytes(SAMPLE.read_bytes())
    assert main([str(tmp_path), "--user", "importer", "--dry-run"]) == 0
    assert "Would import 1 recipes" in capsys.readouterr().out
    assert db.scalar(select(func.count()).select_from(Recipe)) == 0
    assert main([str(tmp_path), "--user", "importer"]) == 0
    assert db.scalar(select(func.count()).select_from(Recipe)) == 1


def test_command_rejects_unknown_user_and_missing_file(tmp_path, db_user):
    assert main([str(tmp_path), "--user", "importer"]) == 2
    (tmp_path / "Recipe.bsmx").write_bytes(SAMPLE.read_bytes())
    assert main([str(tmp_path), "--user", "nobody"]) == 2
