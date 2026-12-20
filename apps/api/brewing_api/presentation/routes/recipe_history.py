import uuid

from fastapi import APIRouter

from brewing_api.application import recipe_history as service
from brewing_api.presentation.dependencies import CurrentUser, Db

router = APIRouter(tags=["recipe history"])


@router.get("/recipes/{recipe_id}/history")
def recipe_history(recipe_id: uuid.UUID, db: Db, user: CurrentUser) -> dict:
    """Every version, newest first: change note, numbers, what changed from the
    version before, and how each of its batches turned out."""
    return service.recipe_history(db, user, recipe_id)


@router.get("/lab/batches/{batch_id}/compare")
def compare(
    batch_id: uuid.UUID, db: Db, user: CurrentUser, with_batch: uuid.UUID | None = None
) -> dict:
    """This batch beside the best batch of the same recipe (or ``with_batch``)."""
    return service.compare_batches(db, user, batch_id, with_batch)
