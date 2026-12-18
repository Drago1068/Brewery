from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from importers.beersmith import load_recipes, load_styles
from sqlalchemy import func, select

from brewing_api.application.beersmith_import import (
    import_beersmith_recipes,
    import_beersmith_styles,
)
from brewing_api.application.recipe_checks import run_checks
from brewing_api.domain.identity.models import User
from brewing_api.domain.recipes.models import Recipe, RecipeVersion
from brewing_api.domain.styles.models import StyleGuideline
from brewing_api.platform.database import SessionLocal

FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def db_user():
    with SessionLocal() as db:
        user = User(username="checker", password_hash="not-used", is_active=True)
        db.add(user)
        db.commit()
        yield db, user


def _version(db, name):
    return db.scalar(
        select(RecipeVersion)
        .join(Recipe, Recipe.id == RecipeVersion.recipe_id)
        .where(Recipe.name == name)
    )


def test_styles_load_with_bjcp_code():
    styles = load_styles(FIXTURES / "beersmith_styles.bsmx")
    assert [(s.guide, s.code) for s in styles] == [("BJCP 2021", "21B"), ("BJCP 2015", "21B")]
    assert styles[0].ibu == (Decimal("25.0000000"), Decimal("60.0000000"))


def test_style_import_is_idempotent(db_user):
    db, user = db_user
    styles = load_styles(FIXTURES / "beersmith_styles.bsmx")
    assert import_beersmith_styles(db, user, styles) == 2
    assert import_beersmith_styles(db, user, styles) == 0
    assert db.scalar(select(func.count()).select_from(StyleGuideline)) == 2


def test_checks_use_the_recipes_own_guide(db_user):
    db, user = db_user
    import_beersmith_styles(db, user, load_styles(FIXTURES / "beersmith_styles.bsmx"))
    import_beersmith_recipes(db, user, load_recipes(FIXTURES / "beersmith_sample.bsmx"))
    version = _version(db, "Sample’s Hazy IPA")
    result = run_checks(db, user, version.id)
    style = result["style"]
    assert (style["name"], style["guide"], style["code"]) == ("New England IPA", "BJCP 2021", "21B")
    assert style["source"] == "imported"
    assert style["ranges"]["ibu"] == ["25.00", "60.00"]
    by_check = {f["check"]: f for f in result["findings"]}
    for metric in ("og", "fg", "abv", "ibu", "srm"):
        assert by_check[metric]["status"] in {"ok", "low", "high"}
        assert by_check[metric]["expected"]
    assert by_check["ibu"]["expected"] == "25-60"
    assert by_check["carbonation"]["status"] == "ok"
    assert by_check["mash_ph"]["status"] == "missing"
    assert by_check["balance"]["status"] == "info"


def test_out_of_range_and_missing_style_are_reported(db_user):
    db, user = db_user
    import_beersmith_styles(db, user, load_styles(FIXTURES / "beersmith_styles.bsmx"))
    hazy = load_recipes(FIXTURES / "beersmith_sample.bsmx")[0]
    weak = replace(
        hazy,
        source_id="70",
        name="Weak hazy",
        fermentables=[replace(f, amount_lb=f.amount_lb / 3) for f in hazy.fermentables],
    )
    unknown = replace(hazy, source_id="71", name="Odd style", style_name="Martian Ale")
    import_beersmith_recipes(db, user, [weak, unknown])
    weak_checks = {
        f["check"]: f for f in run_checks(db, user, _version(db, "Weak hazy").id)["findings"]
    }
    assert weak_checks["og"]["status"] == "low"
    assert "add base malt" in weak_checks["og"]["message"]
    odd = run_checks(db, user, _version(db, "Odd style").id)
    assert odd["style"] is None
    assert any(f["check"] == "style" and f["status"] == "missing" for f in odd["findings"])


def test_checks_endpoint(authenticated_client, recipe_payload):
    created = authenticated_client.post("/api/v1/recipes", json=recipe_payload)
    response = authenticated_client.get(
        f"/api/v1/recipe-versions/{created.json()['version_id']}/checks"
    )
    assert response.status_code == 200, response.text
    assert response.json()["findings"][0]["check"] == "calculations"
    missing = authenticated_client.get(
        "/api/v1/recipe-versions/00000000-0000-0000-0000-000000000000/checks"
    )
    assert missing.status_code == 404
