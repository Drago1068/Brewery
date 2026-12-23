import uuid
from urllib.parse import quote

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from brewing_api.application.beerxml import MAX_BYTES, export_beerxml, import_beerxml
from brewing_api.application.recipe_cost import recipe_cost
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["recipe files"])


class BeerXmlImport(BaseModel):
    xml: str = Field(min_length=1, max_length=MAX_BYTES)
    equipment_profile_id: uuid.UUID | None = None


@router.get("/recipe-versions/{version_id}/cost")
def cost(version_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    """Batch cost from stock lot prices (BeerSmith's cost panel)."""
    return recipe_cost(db, user, version_id)


@router.get("/recipe-versions/{version_id}/beerxml")
def beerxml_export(version_id: uuid.UUID, db: Db, user: CurrentUser) -> Response:
    """The recipe version as a BeerXML 1.0 file."""
    name, text = export_beerxml(db, user, version_id)
    return Response(
        content=text,
        media_type="application/xml",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"},
    )


@router.post("/beerxml/import", status_code=201)
def beerxml_import(command: BeerXmlImport, db: Db, user: CurrentUser) -> dict:
    """New recipes from a BeerXML file; missing ingredients are added to the library."""
    return import_beerxml(db, user, command.xml, command.equipment_profile_id)
