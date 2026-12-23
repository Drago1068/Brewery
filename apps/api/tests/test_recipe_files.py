"""Batch cost from lot prices, and BeerXML export/import."""

from decimal import Decimal

from tests.test_phase2_core import equipment_payload
from tests.test_recipe_actions import _lines, design  # noqa: F401
from tests.test_recipe_process import PROCESS

API = "/api/v1"

OTHER_APP = """<?xml version="1.0" encoding="ISO-8859-1"?>
<RECIPES><RECIPE>
 <NAME>Club Saison</NAME><VERSION>1</VERSION><TYPE>All Grain</TYPE>
 <BATCH_SIZE>37.85</BATCH_SIZE><BOIL_TIME>75</BOIL_TIME><EFFICIENCY>70</EFFICIENCY>
 <STYLE><NAME>Saison</NAME><VERSION>1</VERSION></STYLE>
 <FERMENTABLES>
  <FERMENTABLE><NAME>Pilsner Malt (Dingemans)</NAME><VERSION>1</VERSION><TYPE>Grain</TYPE>
   <AMOUNT>7.5</AMOUNT><YIELD>80</YIELD><COLOR>1.6</COLOR></FERMENTABLE>
  <FERMENTABLE><NAME>Cane Sugar</NAME><VERSION>1</VERSION><TYPE>Sugar</TYPE>
   <AMOUNT>0.5</AMOUNT><YIELD>100</YIELD><COLOR>0</COLOR></FERMENTABLE>
 </FERMENTABLES>
 <HOPS><HOP><NAME>Saaz</NAME><VERSION>1</VERSION><ALPHA>3.5</ALPHA><AMOUNT>0.06</AMOUNT>
   <USE>Boil</USE><TIME>60</TIME><FORM>Pellet</FORM></HOP></HOPS>
 <YEASTS><YEAST><NAME>French Saison</NAME><VERSION>1</VERSION><TYPE>Ale</TYPE><FORM>Liquid</FORM>
   <AMOUNT>0.125</AMOUNT><LABORATORY>Wyeast</LABORATORY><ATTENUATION>83</ATTENUATION></YEAST></YEASTS>
 <MISCS><MISC><NAME>Whirlfloc</NAME><VERSION>1</VERSION><TYPE>Fining</TYPE><USE>Boil</USE>
   <TIME>15</TIME><AMOUNT>1</AMOUNT><AMOUNT_IS_WEIGHT>FALSE</AMOUNT_IS_WEIGHT>
   <DISPLAY_AMOUNT>1 Items</DISPLAY_AMOUNT></MISC></MISCS>
 <MASH><NAME>Step</NAME><VERSION>1</VERSION><GRAIN_TEMP>20</GRAIN_TEMP><MASH_STEPS>
  <MASH_STEP><NAME>Beta</NAME><VERSION>1</VERSION><TYPE>Infusion</TYPE><STEP_TEMP>63</STEP_TEMP><STEP_TIME>40</STEP_TIME></MASH_STEP>
  <MASH_STEP><NAME>Alpha</NAME><VERSION>1</VERSION><TYPE>Temperature</TYPE><STEP_TEMP>72</STEP_TEMP><STEP_TIME>20</STEP_TIME></MASH_STEP>
 </MASH_STEPS></MASH>
 <PRIMARY_AGE>10</PRIMARY_AGE><PRIMARY_TEMP>24</PRIMARY_TEMP>
 <CARBONATION>3.0</CARBONATION><FORCED_CARBONATION>FALSE</FORCED_CARBONATION>
</RECIPE>
<RECIPE><NAME>Empty one</NAME><VERSION>1</VERSION></RECIPE>
</RECIPES>"""


def _price_lot(client, ingredient_id, quantity, cost, unit="g"):
    response = client.post(
        f"{API}/ingredient-lots",
        json={
            "ingredient_id": ingredient_id,
            "lot_code": f"L-{ingredient_id[:8]}",
            "received_quantity": quantity,
            "unit": unit,
            "cost": cost,
        },
    )
    assert response.status_code == 201, response.text


def test_cost_uses_lot_prices_and_lists_unpriced_lines(authenticated_client, design):  # noqa: F811
    malt, hop, _yeast = design["ingredients"]
    _price_lot(authenticated_client, malt["ingredient_id"], "25000", "50.00")  # $2/kg
    _price_lot(authenticated_client, hop["ingredient_id"], "454", "22.70")  # $0.05/g
    cost = authenticated_client.get(f"{API}/recipe-versions/{design['version_id']}/cost").json()
    by_name = {line["category"]: line for line in cost["lines"]}
    assert Decimal(by_name["FERMENTABLE"]["cost"]) == Decimal("9.00")  # 4.5 kg
    assert Decimal(by_name["HOP"]["cost"]) == Decimal("1.50")  # 30 g
    assert by_name["YEAST"]["cost"] is None
    assert cost["lines_without_price"] == 1
    assert Decimal(cost["total"]) == Decimal("10.50")
    # 20 L is about 42.3 pints
    assert Decimal(cost["per_pint"]) == Decimal("0.25")


def test_beerxml_round_trip_keeps_the_recipe(authenticated_client, design):  # noqa: F811
    saved = authenticated_client.post(
        f"{API}/recipe-versions/{design['version_id']}/new-version",
        json={"change_note": "Process", "ingredients": _lines(design), **PROCESS},
    ).json()
    saved = authenticated_client.get(f"{API}/recipe-designs/{saved['version_id']}").json()
    response = authenticated_client.get(f"{API}/recipe-versions/{saved['version_id']}/beerxml")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    xml = response.text
    assert "<RECIPES>" in xml and "<NAME>House Pale</NAME>" in xml
    assert "<USE>Boil</USE>" in xml and "<STEP_TEMP>67</STEP_TEMP>" in xml
    assert "<CARBONATION>2.6</CARBONATION>" in xml

    imported = authenticated_client.post(f"{API}/beerxml/import", json={"xml": xml})
    assert imported.status_code == 201, imported.text
    body = imported.json()
    assert body["ingredients_added"] == 0  # same library: every ingredient matched
    assert [r["name"] for r in body["created"]] == ["House Pale"]
    copy = authenticated_client.get(
        f"{API}/recipe-designs/{body['created'][0]['version_id']}"
    ).json()
    assert copy["recipe_id"] != design["recipe_id"]
    for key in ("og", "ibu_estimate", "color_srm_estimate"):
        assert abs(
            Decimal(copy["calculations"][key]) - Decimal(saved["calculations"][key])
        ) < Decimal("0.5"), key
    assert [s["name"] for s in copy["process"]["mash"]["steps"]] == [
        "Protein rest",
        "Saccharification",
        "Mash out",
    ]
    assert copy["process"]["fermentation"]["steps"][0]["days"] == "7"


def test_import_from_another_app_adds_missing_ingredients(authenticated_client, design):  # noqa: F811
    response = authenticated_client.post(f"{API}/beerxml/import", json={"xml": OTHER_APP})
    assert response.status_code == 201, response.text
    body = response.json()
    assert [r["name"] for r in body["created"]] == ["Club Saison"]
    assert body["skipped"][0]["name"] == "Empty one"
    assert body["ingredients_added"] == 5
    saison = authenticated_client.get(
        f"{API}/recipe-designs/{body['created'][0]['version_id']}"
    ).json()
    assert saison["style_name"] == "Saison"
    assert saison["boil_duration_minutes"] == 75
    stages = {line["use_stage"] for line in saison["ingredients"]}
    assert stages == {"MASH", "BOIL", "FERMENTATION"}
    assert saison["calculations"]["apparent_attenuation_assumption"] == "0.83"
    assert Decimal("1.045") < Decimal(saison["calculations"]["og"]) < Decimal("1.080")
    assert saison["process"]["mash"]["steps"][1]["name"] == "Alpha"
    assert saison["process"]["carbonation"]["method"] == "bottle"
    again = authenticated_client.post(f"{API}/beerxml/import", json={"xml": OTHER_APP}).json()
    assert again["ingredients_added"] == 0


def test_import_refuses_entities_and_junk(authenticated_client, design):  # noqa: F811
    bomb = '<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><RECIPES>&a;</RECIPES>'
    response = authenticated_client.post(f"{API}/beerxml/import", json={"xml": bomb})
    assert response.status_code in (400, 422)
    junk = authenticated_client.post(f"{API}/beerxml/import", json={"xml": "not xml"})
    assert junk.status_code in (400, 422)
    none = authenticated_client.post(f"{API}/beerxml/import", json={"xml": "<RECIPES/>"})
    assert "No <RECIPE>" in none.text


def test_import_uses_the_named_equipment_profile(authenticated_client, design):  # noqa: F811
    other = authenticated_client.post(
        f"{API}/equipment-profiles",
        json=equipment_payload("Ten Gallon"),
    )
    assert other.status_code == 201, other.text
    xml = OTHER_APP.replace(
        "<STYLE>", "<EQUIPMENT><NAME>ten gallon</NAME><VERSION>1</VERSION></EQUIPMENT><STYLE>"
    )
    body = authenticated_client.post(f"{API}/beerxml/import", json={"xml": xml}).json()
    assert body["equipment"] == "Ten Gallon"
    saison = authenticated_client.get(
        f"{API}/recipe-designs/{body['created'][0]['version_id']}"
    ).json()
    assert saison["equipment_profile_id"] == other.json()["id"]
