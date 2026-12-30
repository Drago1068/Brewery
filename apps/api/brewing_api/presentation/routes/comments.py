"""Comments on any screen. Reviewers can use these, unlike the rest of the app's saves."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from brewing_api.application import comments as service
from brewing_api.presentation.dependencies import CurrentPerson, Db

# A path inside the app and nothing else, because the list turns it into a link.
Page = Annotated[
    str, Field(max_length=200, pattern=r"^/(?:[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*)?$")
]


class CommentCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    page: Page
    page_title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)


class CommentUpdate(BaseModel):
    done: bool


class CommentResponse(BaseModel):
    id: uuid.UUID
    created_at: datetime
    author: str
    page: str
    page_title: str
    body: str
    done: bool
    can_delete: bool


router = APIRouter(prefix="/comments", tags=["comments"])


@router.get("", response_model=list[CommentResponse])
def comments(
    person: CurrentPerson, db: Db, page: Annotated[str | None, Query(max_length=200)] = None
) -> list[dict]:
    return service.listing(db, person, page)


@router.post("", response_model=CommentResponse, status_code=201)
def add_comment(command: CommentCreate, person: CurrentPerson, db: Db) -> dict:
    return service.add(db, person, command)


@router.patch("/{comment_id}", response_model=CommentResponse)
def update_comment(
    comment_id: uuid.UUID, command: CommentUpdate, person: CurrentPerson, db: Db
) -> dict:
    return service.set_done(db, person, comment_id, command.done)


@router.delete("/{comment_id}", status_code=204)
def delete_comment(comment_id: uuid.UUID, person: CurrentPerson, db: Db) -> None:
    service.remove(db, person, comment_id)
