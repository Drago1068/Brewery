"""AI recipe ideas: what the model sees, how its item numbers become recipe lines with our
own numbers, stock worked out live, and the link to the saved recipe. The model is faked."""

import uuid
from decimal import Decimal

import pytest

from brewing_api.application.recipe_ideas import IdeaLine, IdeasAnswer, NewRecipe, RecipePick
from brewing_api.main import app
from brewing_api.platform.config import get_settings
from brewing_api.presentation.routes.recipe_ideas import get_idea_maker
from tests.test_phase2_core import equipment_payload
from tests.test_stock import _batch

API = "/api/v1"
LB = Decimal("453.59237")


class FakeMaker:
    model = "fake-maker"

    def __init__(self):
        self.contexts = []
        self.answer = None

    def suggest(self, context):
        self.contexts.append(context)
        return self.answer(context) if callable(self.answer) else self.answer


@pytest.fixture
def maker():
    fake = FakeMaker()
    app.dependency_overrides[get_idea_maker] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_idea_maker, None)


def _number(context, name):
    for item in context["on_the_shelf"]:
        if item["name"] == name:
            return item["item"]
    return next(int(i.split(":")[0]) for i in context["can_be_bought"] if f": {name}," in i)


def _new(lines, **changes):
    fields = {
        "name": "Shelf Pale",
        "style": "American Pale Ale",
        "pitch": "Citrus and biscuit",
        "why": "Uses the Cascade",
        "lines": lines,
        "mash_f": 151,
        "mash_minutes": 60,
        "boil_minutes": 60,
        "ferment_f": 66,
        "ferment_days": 10,
        "watch_for": "Old hops: smell them first",
    }
    return NewRecipe(**(fields | changes))


def _pale(context, **changes):
    lines = [
        IdeaLine(item=_number(context, "Pale Malt"), amount=9, use="MASH"),
        IdeaLine(item=_number(context, "Cascade"), amount=1, use="BOIL", minutes=60),
        IdeaLine(item=_number(context, "Cascade"), amount=1, use="WHIRLPOOL", whirlpool_f=170),
        IdeaLine(item=_number(context, "US-05"), amount=1, use="FERMENTATION"),
    ]
    return _new(lines, **changes)


@pytest.fixture
def shelf(authenticated_client):
    """10 lb of malt and 1.5 oz of Cascade on hand; no yeast; one recipe."""
    client = authenticated_client
    _, malt, hop, yeast = _batch(client)
    for item, amount in ((malt, 10 * LB), (hop, Decimal("42.524"))):
        body = {"mode": "add", "amount": str(amount)}
        assert client.post(f"{API}/stock/{item['id']}", json=body).status_code == 200
    return client, malt, hop, yeast


def test_off_without_a_key(authenticated_client, monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", None)
    assert authenticated_client.get(f"{API}/recipe-ideas").json() == {"enabled": False, "runs": []}
    refused = authenticated_client.post(f"{API}/recipe-ideas", json={})
    assert (refused.status_code, refused.json()["code"]) == (503, "AI_REVIEW_OFF")


def test_nothing_in_stock_asks_nothing(authenticated_client, maker):
    _batch(authenticated_client)
    response = authenticated_client.post(f"{API}/recipe-ideas", json={})
    assert response.status_code == 422
    assert maker.contexts == []


def test_context_has_shelf_library_and_recipes(shelf, maker):
    client, *_ = shelf
    maker.answer = lambda c: IdeasAnswer(
        my_recipes=[RecipePick(recipe=1, why="Close", swaps=[])], new_recipes=[]
    )
    response = client.post(f"{API}/recipe-ideas", json={"wish": " hoppy ", "max_buy": 2})
    assert response.status_code == 201, response.text
    context = maker.contexts[0]
    assert (context["wish"], context["max_ingredients_to_buy"]) == ("hoppy", 2)
    malt = next(i for i in context["on_the_shelf"] if i["name"] == "Pale Malt")
    assert (malt["on_hand"], malt["unit"]) == (10, "lb")
    # 37 ppg at 75% in 20 L (5.28 gal)
    assert malt["gravity_points_per_unit"] == pytest.approx(5.25, abs=0.01)
    assert context["can_be_bought"] == ["3: US-05, each"]
    (recipe,) = context["my_recipes"]
    assert recipe["name"] == "Stock Pale"
    assert any("Pale Malt" in line for line in recipe["missing"])
    assert "id" not in str(sorted(recipe))
    pick = response.json()["my_recipes"][0]
    assert pick["recipe"]["name"] == "Stock Pale"

    client.post(f"{API}/recipe-ideas", json={"max_buy": 0})
    assert maker.contexts[1]["can_be_bought"] == []


def test_new_recipe_gets_our_numbers_and_live_stock(shelf, maker):
    client, malt, hop, yeast = shelf
    maker.answer = lambda c: IdeasAnswer(my_recipes=[], new_recipes=[_pale(c)])
    idea = client.post(f"{API}/recipe-ideas", json={}).json()["new_recipes"][0]
    # 9 lb x 5.25 points, the editor's own calculation
    assert float(idea["numbers"]["og"]) == pytest.approx(1.0473, abs=0.0005)
    assert Decimal(idea["lines"][0]["amount"]) == (9 * LB).quantize(Decimal("0.0001"))
    assert float(idea["lines"][2]["whirlpool_temperature_c"]) == pytest.approx(76.67)
    stock = {line["name"]: Decimal(line["short"]) for line in idea["stock"]}
    assert stock["Pale Malt"] == 0
    assert float(stock["Cascade"]) == pytest.approx(14.175, abs=0.01)
    assert stock["US-05"] == 1

    client.post(f"{API}/stock/{yeast['id']}", json={"mode": "add", "amount": "2"})
    listed = client.get(f"{API}/recipe-ideas").json()["runs"][0]["new_recipes"][0]
    assert next(x for x in listed["stock"] if x["name"] == "US-05")["short"] in ("0", 0, "0.0000")


def test_bad_answers_are_dropped_or_flagged(shelf, maker):
    client, *_ = shelf

    def answer(context):
        odd = _pale(context, mash_f=66, style="My Own Thing")
        odd.lines += [
            IdeaLine(item=999, amount=1, use="MASH"),
            IdeaLine(item=_number(context, "Cascade"), amount=0, use="BOIL"),
            IdeaLine(item=_number(context, "Cascade"), amount=0.5, use="BOIL"),
        ]
        no_grain = _new([IdeaLine(item=_number(context, "Cascade"), amount=1, use="DRY_HOP")])
        picks = [RecipePick(recipe=n, why="x", swaps=[]) for n in (77, 1, 1)]
        return IdeasAnswer(my_recipes=picks, new_recipes=[no_grain, odd])

    maker.answer = answer
    body = client.post(f"{API}/recipe-ideas", json={}).json()
    assert len(body["my_recipes"]) == 1
    (idea,) = body["new_recipes"]
    assert len(idea["lines"]) == 5
    assert idea["lines"][-1]["timing_minutes"] == 60
    assert float(idea["mash"]["temperature_c"]) == pytest.approx(66.67)
    text = " ".join(idea["checks"])
    for part in ("mash temperature", "not in your library", "no usable amount", "60 min"):
        assert part in text


def test_no_workable_idea_is_an_error_and_not_stored(shelf, maker):
    client, *_ = shelf
    maker.answer = IdeasAnswer(my_recipes=[], new_recipes=[_new([])])
    assert client.post(f"{API}/recipe-ideas", json={}).status_code == 400
    assert client.get(f"{API}/recipe-ideas").json()["runs"] == []


def test_saving_an_idea_links_the_recipe_until_it_is_deleted(shelf, maker):
    client, *_ = shelf
    maker.answer = lambda c: IdeasAnswer(my_recipes=[], new_recipes=[_pale(c)])
    run = client.post(f"{API}/recipe-ideas", json={}).json()
    link = f"{API}/recipe-ideas/{run['id']}/new/1"
    idea = client.get(link).json()
    body = {
        "name": idea["name"],
        "style_name": idea["style_name"],
        "equipment_profile_id": idea["equipment_profile_id"],
        "batch_size_liters": idea["batch_size_liters"],
        "boil_duration_minutes": idea["boil_minutes"],
        "apparent_attenuation": idea["attenuation"],
        "ingredients": idea["lines"],
        "ideas_id": run["id"],
        "idea_number": 1,
    }
    wrong = client.post(f"{API}/recipe-designs", json={**body, "ideas_id": str(uuid.uuid4())})
    assert wrong.status_code == 404
    assert len(client.get(f"{API}/recipes").json()) == 1

    created = client.post(f"{API}/recipe-designs", json=body)
    assert created.status_code == 201, created.text
    assert created.json()["calculations"]["og"] == idea["numbers"]["og"]
    assert created.json()["calculations"]["ibu_estimate"] == idea["numbers"]["ibu"]
    assert client.get(link).json()["saved_version_id"] == created.json()["version_id"]
    assert client.delete(f"{API}/recipes/{created.json()['recipe_id']}").status_code == 204
    assert client.get(link).json()["saved_version_id"] is None


def test_another_brewery_sees_no_ideas(shelf, maker):
    client, *_ = shelf
    maker.answer = lambda c: IdeasAnswer(my_recipes=[], new_recipes=[_pale(c)])
    run = client.post(f"{API}/recipe-ideas", json={}).json()
    added = client.post(f"{API}/access/breweries", json={"name": "Production"}).json()
    other = next(b["id"] for b in added["breweries"] if b["name"] == "Production")
    assert client.post(f"{API}/auth/brewery", json={"brewery_id": other}).status_code == 200
    assert client.get(f"{API}/recipe-ideas").json()["runs"] == []
    assert client.get(f"{API}/recipe-ideas/{run['id']}/new/1").status_code == 404


def test_a_cut_off_answer_is_a_plain_message():
    from types import SimpleNamespace

    from brewing_api.application.ai_review import ask_claude
    from brewing_api.application.errors import DomainError

    def parse(**_):
        raise ValueError("EOF while parsing")

    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    with pytest.raises(DomainError, match="incomplete"):
        ask_claude(client, "m", "s", "p", IdeasAnswer, "recipe ideas")


def test_long_libraries_are_cut_to_what_the_brewer_uses(shelf, maker, monkeypatch):
    client, *_ = shelf
    monkeypatch.setattr("brewing_api.application.recipe_ideas.KNOWN_ENOUGH", 1)
    base = {"potential_ppg": "37", "color_lovibond": "3", "type": "Grain"}
    for name, category, unit, attributes in (
        ("Never Used Yeast", "YEAST", "each", {}),
        ("Maris Otter", "FERMENTABLE", "g", {**base, "max_in_batch_percent": "100"}),
    ):
        body = {"name": name, "category": category, "canonical_unit": unit}
        made = client.post(f"{API}/ingredients", json={**body, "attributes": attributes})
        assert made.status_code == 201, made.text
    maker.answer = lambda c: IdeasAnswer(my_recipes=[], new_recipes=[_pale(c)])
    client.post(f"{API}/recipe-ideas", json={})
    offered = " ".join(maker.contexts[0]["can_be_bought"])
    assert "US-05" in offered and "Maris Otter" in offered
    assert "Never Used Yeast" not in offered


def test_ideas_fit_the_chosen_equipment(shelf, maker):
    client, *_ = shelf
    profile = equipment_payload("Big kettle") | {"default_batch_liters": "40"}
    big = client.post(f"{API}/equipment-profiles", json=profile).json()
    maker.answer = lambda c: IdeasAnswer(my_recipes=[], new_recipes=[_pale(c)])
    body = {"equipment_profile_id": big["id"]}
    idea = client.post(f"{API}/recipe-ideas", json=body).json()["new_recipes"][0]
    assert (idea["equipment_profile_id"], Decimal(idea["batch_size_liters"])) == (big["id"], 40)
    assert float(idea["numbers"]["og"]) == pytest.approx(1.0236, abs=0.0005)
    body = {"equipment_profile_id": str(uuid.uuid4())}
    assert client.post(f"{API}/recipe-ideas", json=body).status_code == 404
