import os
from decimal import Decimal
from pathlib import Path

import pytest
from importers.beersmith import load_equipment, load_recipes, parse_bsmx, recipes_from_tree

SAMPLE = Path(__file__).parent / "fixtures" / "beersmith_sample.bsmx"


@pytest.fixture(scope="module")
def recipes():
    return {r.name: r for r in load_recipes(SAMPLE)}


def test_reads_every_recipe_with_its_folder(recipes):
    assert set(recipes) == {"Sample’s Hazy IPA", "Unfiled Blonde"}
    assert recipes["Sample’s Hazy IPA"].folder == "Brewed Beers"
    assert recipes["Unfiled Blonde"].folder is None


def test_html_entities_are_decoded(recipes):
    ipa = recipes["Sample’s Hazy IPA"]
    assert ipa.notes == "Water too soft – add CaCl next time"


def test_volumes_and_weights_are_converted_to_us_brewing_units(recipes):
    ipa = recipes["Sample’s Hazy IPA"]
    eq = ipa.equipment
    assert eq is not None
    assert eq.name == "Sample 10 Gal"
    assert eq.batch_volume_gal == Decimal("11")
    assert eq.boil_volume_gal == Decimal("13")
    assert eq.boil_off_gal_per_hr == Decimal("0.75")
    assert eq.trub_loss_gal == Decimal("0.5")
    assert eq.fermenter_loss_gal == Decimal("1")
    assert eq.mash_tun_deadspace_gal == Decimal("0.4")
    assert ipa.fermentables[0].amount_lb == Decimal("20")
    assert ipa.waters[0].amount_gal == Decimal("16")


def test_ingredients_and_codes(recipes):
    ipa = recipes["Sample’s Hazy IPA"]
    assert [f.type for f in ipa.fermentables] == ["grain", "sugar"]
    bitter, whirlpool, dry = ipa.hops
    assert (bitter.use, bitter.time_min, bitter.form) == ("boil", Decimal("60"), "pellet")
    assert (whirlpool.use, whirlpool.whirlpool_temp_f) == ("aroma", Decimal("180"))
    assert (dry.use, dry.dry_hop_days, dry.form) == ("dry_hop", Decimal("3"), "leaf")
    assert bitter.dry_hop_days is None and bitter.whirlpool_temp_f is None
    assert ipa.yeasts[0].name == "London Ale III"
    assert ipa.yeasts[0].product_id == "1318"
    assert (ipa.miscs[0].use, ipa.miscs[0].units_code) == ("mash", "1")
    assert ipa.waters[0].chloride_ppm == Decimal("25")
    assert [s.name for s in ipa.mash_steps] == ["Saccharification", "Mash Out"]
    assert ipa.mash_profile == "Single Infusion, Full Body"
    assert (ipa.style_name, ipa.style_guide) == ("New England IPA", "BJCP 2021")


def test_only_entered_measurements_are_returned(recipes):
    ipa = recipes["Sample’s Hazy IPA"]
    m = ipa.measured
    assert m.og == Decimal("1.064")
    assert m.fg == Decimal("1.012")
    assert m.fermenter_volume_gal == Decimal("11")
    assert m.mash_ph == Decimal("5.3")
    assert m.mash_gravity is None  # BeerSmith estimate, flag not set
    blonde = recipes["Unfiled Blonde"]
    assert blonde.measured.og is None
    assert not blonde.measured.any()


def test_equipment_file_is_read_from_the_same_structure():
    profiles = load_equipment(SAMPLE)
    assert [p.name for p in profiles] == ["Sample 10 Gal"]


def test_unknown_entities_do_not_break_parsing():
    root = parse_bsmx(
        "<Recipe><Data><Recipe><F_R_NAME>A &notarealentity; B</F_R_NAME></Recipe></Data></Recipe>"
    )
    assert recipes_from_tree(root)[0].name == "A &notarealentity; B"


@pytest.mark.skipif(
    not os.environ.get("BEERSMITH_BACKUP_DIR"),
    reason="set BEERSMITH_BACKUP_DIR to an unzipped BeerSmith backup to run",
)
def test_real_backup_loads_without_errors():
    backup = Path(os.environ["BEERSMITH_BACKUP_DIR"])
    recipes = load_recipes(backup / "Recipe.bsmx")
    assert recipes
    assert any(r.fermentables for r in recipes)
    assert load_equipment(backup / "Equipment.bsmx")


def test_a_folder_exported_on_its_own_is_read():
    """BeerSmith's folder export roots the file at the folder name, e.g. <10G-Recipes>."""
    from importers.beersmith import parse_bsmx, recipes_from_tree

    text = (
        "<10G-Recipes><Name>10G Recipes</Name><Data><Recipe><_PERMID_>7</_PERMID_>"
        "<F_R_NAME>Westvleteren Blond</F_R_NAME><Data><Style><F_S_NAME>Belgian Single</F_S_NAME>"
        "</Style></Data></Recipe></Data></10G-Recipes>"
    )
    [recipe] = recipes_from_tree(parse_bsmx(text))
    assert (recipe.name, recipe.folder, recipe.style_name) == (
        "Westvleteren Blond",
        "10G Recipes",
        "Belgian Single",
    )
