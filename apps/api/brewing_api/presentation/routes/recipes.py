import uuid

from fastapi import APIRouter, Response, status
from sqlalchemy import func, select

from brewing_api.application import recipe_actions as actions
from brewing_api.application import recipes as service
from brewing_api.application.recipe_rating import recipe_rating, recipe_ratings
from brewing_api.domain.recipes.models import RecipeVersion
from brewing_api.presentation.dependencies import CurrentUser, Db
from brewing_api.presentation.phase2_schemas import (
    RecipeCopyRequest,
    RecipeNewVersionRequest,
    RecipeVersionSummary,
)
from brewing_api.presentation.schemas import RecipeCreate, RecipeResponse

router = APIRouter(prefix="/recipes", tags=["recipes"])
versions_router = APIRouter(prefix="/recipe-versions", tags=["recipes"])


def serialize(
    recipe: object, version: object, version_count: int = 1, rating: dict | None = None
) -> RecipeResponse:
    calc = version.calculation_outputs or {}
    source = version.source_record or {}
    og = calc.get("og") or (str(version.target_og) if version.target_og else None)
    return RecipeResponse(
        id=recipe.id,
        name=recipe.name,
        version_id=version.id,
        version_number=version.version_number,
        target_mash_temperature=version.target_mash_temperature,
        mash_temperature_unit=version.mash_temperature_unit,
        target_mash_ph=version.target_mash_ph,
        mash_ph_tolerance=version.mash_ph_tolerance,
        target_mash_gravity=version.target_mash_gravity,
        mash_gravity_tolerance=version.mash_gravity_tolerance,
        planned_mash_duration_minutes=version.planned_mash_duration_minutes,
        style_name=version.style_name,
        batch_size_liters=version.batch_size_liters,
        og=og,
        fg=calc.get("fg_estimate"),
        abv_percent=calc.get("abv_percent_estimate"),
        ibu=calc.get("ibu_estimate"),
        color_srm=calc.get("color_srm_estimate"),
        version_count=version_count,
        updated_at=version.created_at,
        folder=source.get("folder"),
        rating=rating["stars"] if rating else None,
        rated_batches=len(rating["batches"]) if rating else 0,
    )


@router.post("", response_model=RecipeResponse, status_code=status.HTTP_201_CREATED)
def create(command: RecipeCreate, db: Db, user: CurrentUser) -> RecipeResponse:
    recipe, version = service.create_recipe(db, user, command)
    return serialize(recipe, version)


@router.get("", response_model=list[RecipeResponse])
def list_recipes(db: Db, user: CurrentUser) -> list[RecipeResponse]:
    rows = service.list_owned_recipes(db, user)
    counts = (
        dict(
            db.execute(
                select(RecipeVersion.recipe_id, func.count())
                .where(RecipeVersion.recipe_id.in_([recipe.id for recipe, _ in rows]))
                .group_by(RecipeVersion.recipe_id)
            ).all()
        )
        if rows
        else {}
    )
    ratings = recipe_ratings(db, user)
    return [
        serialize(recipe, version, counts.get(recipe.id, 1), ratings.get(recipe.id))
        for recipe, version in rows
    ]


@router.get("/{recipe_id}/rating")
def rating(recipe_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    """The recipe's stars and the batches they come from."""
    return recipe_rating(db, user, recipe_id)


@router.get("/{recipe_id}/versions", response_model=list[RecipeVersionSummary])
def list_versions(recipe_id: uuid.UUID, db: Db, user: CurrentUser):
    return actions.list_versions(db, user, recipe_id)


@router.delete("/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(recipe_id: uuid.UUID, db: Db, user: CurrentUser) -> Response:
    actions.delete_recipe(db, user, recipe_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@versions_router.post("/{version_id}/copy", status_code=status.HTTP_201_CREATED)
def copy_version(version_id: uuid.UUID, command: RecipeCopyRequest, db: Db, user: CurrentUser):
    version = actions.copy_version(db, user, version_id, command.name)
    return {"recipe_id": version.recipe_id, "version_id": version.id}


@versions_router.post("/{version_id}/new-version", status_code=status.HTTP_201_CREATED)
def new_version(version_id: uuid.UUID, command: RecipeNewVersionRequest, db: Db, user: CurrentUser):
    version = actions.save_new_version(db, user, version_id, command)
    return {
        "recipe_id": version.recipe_id,
        "version_id": version.id,
        "version_number": version.version_number,
    }


@versions_router.delete("/{version_id}")
def delete_version(version_id: uuid.UUID, db: Db, user: CurrentUser):
    return {"next_version_id": actions.delete_version(db, user, version_id)}
