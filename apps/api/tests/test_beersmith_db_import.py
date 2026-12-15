import os
import statistics
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from importers.beersmith import Misc, load_recipes
from sqlalchemy import func, select

from brewing_api.application.beersmith_import import import_beersmith_recipes
from brewing_api.application.brew_day import start_session
from brewing_api.application.brewing_core import clone_recipe_version
from brewing_api.application.errors import DomainError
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
from brewing_api.presentation.phase2_schemas import RecipeScaleRequest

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
    assert version.model_versions["source"] == "beersmith3-import-v2"
    # Our own numbers are calculated so the version can be scaled; BeerSmith's stay separate.
    assert version.calculation_inputs["mash_temperature_c"] == "67.78"
    assert Decimal(version.calculation_outputs["og"]) > Decimal("1.040")
    assert Decimal(version.calculation_outputs["ibu_estimate"]) > 0
    assert version.apparent_attenuation == Decimal("0.73000")
    assert version.equipment_snapshot["brewhouse_efficiency"] == "0.72000"
    # BeerSmith recorded no mash pH or mash gravity target, so none is invented.
    assert version.target_mash_ph is None
    assert version.target_mash_gravity is None

    source = version.source_record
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
    assert whirlpool.whirlpool_temperature_c == Decimal("82.22")
    assert whirlpool.hop_alpha_acid_percent == Decimal("11.500")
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


def _hazy(recipes):
    return next(r for r in recipes if r.name.startswith("Sample"))


def test_changed_recipe_becomes_new_version(db_user):
    db, user = db_user
    recipes = load_recipes(SAMPLE)
    import_beersmith_recipes(db, user, recipes)
    hazy = _hazy(recipes)
    changed = replace(hazy, hops=[replace(hazy.hops[0], amount_oz=Decimal("2"))] + hazy.hops[1:])
    report = import_beersmith_recipes(db, user, [changed])
    assert report.recipes_updated == 1
    assert report.recipes_imported == 0
    versions = list(db.scalars(select(RecipeVersion).order_by(RecipeVersion.version_number)))
    assert [v.version_number for v in versions] == [1, 2]
    assert versions[0].recipe_id == versions[1].recipe_id
    # Filing it in another folder is not a change to the recipe.
    moved = replace(changed, folder="Archive")
    again = import_beersmith_recipes(db, user, [moved])
    assert again.recipes_updated == 0
    assert again.recipes_already_present == 1


def test_hop_alpha_is_kept_per_recipe_line(db_user):
    db, user = db_user
    hazy = _hazy(load_recipes(SAMPLE))
    low = replace(hazy, source_id="91", name="Low alpha")
    high = replace(
        hazy,
        source_id="92",
        name="High alpha",
        hops=[replace(hazy.hops[0], alpha_pct=Decimal("15"))] + hazy.hops[1:],
    )
    import_beersmith_recipes(db, user, [low, high])
    citra = db.scalar(select(Ingredient).where(Ingredient.name == "Citra"))
    alphas = {}
    ibus = {}
    for name in ("Low alpha", "High alpha"):
        version = _version(db, name)
        line = db.scalar(
            select(RecipeIngredient).where(
                RecipeIngredient.recipe_version_id == version.id,
                RecipeIngredient.ingredient_id == citra.id,
            )
        )
        alphas[name] = line.hop_alpha_acid_percent
        ibus[name] = Decimal(version.calculation_outputs["ibu_estimate"])
    assert alphas == {"Low alpha": Decimal("12.000"), "High alpha": Decimal("15.000")}
    assert ibus["High alpha"] > ibus["Low alpha"]


def test_missing_targets_stay_blank_and_block_brewing(db_user):
    db, user = db_user
    hazy = _hazy(load_recipes(SAMPLE))
    bare = replace(hazy, source_id="93", name="No targets", mash_steps=[], target_og=None)
    import_beersmith_recipes(db, user, [bare])
    version = _version(db, "No targets")
    assert version.target_mash_temperature is None
    assert version.target_mash_ph is None
    assert version.target_mash_gravity is None
    assert version.target_og is None
    with pytest.raises(DomainError, match="mash temperature, mash pH, mash gravity"):
        start_session(db, user, version.id)


def test_spoon_measured_salts_are_weighed(db_user):
    db, user = db_user
    hazy = _hazy(load_recipes(SAMPLE))
    salty = replace(
        hazy,
        source_id="94",
        name="Salty",
        miscs=[
            Misc("Gypsum (Calcium Sulfate)", Decimal("2"), "tsp", "6", "mash", "1"),
            Misc("Lactic Acid", Decimal("1"), "tsp", "6", "mash", "1"),
        ],
    )
    import_beersmith_recipes(db, user, [salty])
    version = _version(db, "Salty")
    lines = {
        db.get(Ingredient, line.ingredient_id).name: line
        for line in db.scalars(
            select(RecipeIngredient).where(RecipeIngredient.recipe_version_id == version.id)
        )
    }
    gypsum = lines["Gypsum (Calcium Sulfate)"]
    assert (gypsum.amount, gypsum.unit) == (Decimal("8.0000"), "g")
    assert lines["Lactic Acid"].unit == "L"


def test_imported_version_can_be_scaled(db_user):
    db, user = db_user
    import_beersmith_recipes(db, user, load_recipes(SAMPLE))
    version = _version(db, "Sample’s Hazy IPA")
    scaled = clone_recipe_version(
        db, user, version.id, RecipeScaleRequest(target_batch_liters=Decimal("20.82"))
    )
    assert scaled["version_number"] == 2
    lines = {
        (line.use_stage, line.unit): line
        for line in scaled["ingredients"]
        if line.hop_alpha_acid_percent is not None
    }
    assert lines[("WHIRLPOOL", "g")].hop_alpha_acid_percent == Decimal("11.500")
    assert Decimal(scaled["calculations"]["batch_liters"]) == Decimal("20.82")


def test_beersmith_default_og_is_not_a_target(db_user):
    db, user = db_user
    hazy = _hazy(load_recipes(SAMPLE))
    default = replace(hazy, source_id="95", name="Default OG", target_og=Decimal("1.0500000"))
    import_beersmith_recipes(db, user, [default])
    version = _version(db, "Default OG")
    assert version.target_og is None
    assert version.source_record["beersmith_targets"]["og"] == "1.05"


def test_og_matches_beersmith_formula(db_user):
    """BeerSmith: points = sum(lb x yield% x 46.214 x efficiency) / batch gallons."""
    db, user = db_user
    hazy = _hazy(load_recipes(SAMPLE))
    equipment = replace(
        hazy.equipment,
        name="Golden 11 gal",
        batch_volume_gal=Decimal("11"),
        efficiency_pct=Decimal("72"),
    )
    grain = replace(
        hazy.fermentables[0],
        name="Golden 2-row",
        amount_lb=Decimal("20"),
        yield_pct=Decimal("80"),
    )
    golden = replace(
        hazy, source_id="96", name="Golden OG", equipment=equipment, fermentables=[grain]
    )
    import_beersmith_recipes(db, user, [golden])
    version = _version(db, "Golden OG")
    expected = 1 + Decimal("20") * Decimal("0.80") * Decimal("46.214") * Decimal("0.72") / 11 / 1000
    assert abs(Decimal(version.calculation_outputs["og"]) - expected) < Decimal("0.0005")


@pytest.mark.skipif(
    not os.environ.get("BEERSMITH_BACKUP_DIR"),
    reason="set BEERSMITH_BACKUP_DIR to an unzipped BeerSmith backup to run",
)
def test_real_backup_og_matches_beersmith_desired_og(db_user):
    """Recipes whose desired OG was set in BeerSmith (not its 1.050 default) should
    land within a point or so of our calculated OG."""
    db, user = db_user
    backup = Path(os.environ["BEERSMITH_BACKUP_DIR"])
    import_beersmith_recipes(db, user, load_recipes(backup / "Recipe.bsmx"))
    differences = []
    for version in db.scalars(select(RecipeVersion)):
        desired = version.source_record["beersmith_targets"]["og"]
        if version.calculation_outputs and version.target_og:
            ours = Decimal(version.calculation_outputs["og"])
            differences.append(abs(ours - Decimal(desired)) * 1000)
    assert len(differences) >= 10
    assert statistics.median(differences) <= Decimal("1.5")


@pytest.mark.skipif(
    not os.environ.get("BEERSMITH_BACKUP_DIR"),
    reason="set BEERSMITH_BACKUP_DIR to an unzipped BeerSmith backup to run",
)
def test_real_backup_ibu_matches_beersmith(db_user):
    """BeerSmith saves its IBU for each hop addition; our recipe totals should land
    within a few percent of their sum."""
    db, user = db_user
    backup = Path(os.environ["BEERSMITH_BACKUP_DIR"])
    import_beersmith_recipes(db, user, load_recipes(backup / "Recipe.bsmx"))
    errors = []
    for version in db.scalars(select(RecipeVersion)):
        theirs = Decimal(version.source_record["beersmith_targets"]["ibu"] or "0")
        if version.calculation_outputs and theirs > 3:
            ours = Decimal(version.calculation_outputs["ibu_estimate"])
            errors.append(abs(ours / theirs - 1))
    assert len(errors) >= 10
    assert statistics.median(errors) <= Decimal("0.04")
