"""The Academy: lessons, tests, review, own lessons, and lessons for what is on screen."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from brewing_api.application import academy as service
from brewing_api.application import academy_links as links
from brewing_api.application import skills
from brewing_api.presentation.dependencies import CurrentPerson, CurrentUser, Db
from brewing_api.presentation.phase2_schemas import RecipeIngredientInput

router = APIRouter(prefix="/academy", tags=["academy"])

Kind = Literal["lesson", "module", "exam", "review"]
Step = Literal["design", "starter", "water", "mash", "boil", "ferment", "package", "results"]


def _text(maximum: int):
    return Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=maximum)
    ]


class Answers(BaseModel):
    answers: dict[str, int | None] = Field(
        max_length=200,
        description="Question id to the chosen option's key, or null for I don't know",
    )


class OwnQuestion(BaseModel):
    number: int | None = Field(default=None, ge=1)
    prompt: _text(500)
    options: list[_text(300)] = Field(min_length=2, max_length=6)
    answer: int = Field(ge=0)
    explanation: _text(1000)

    @field_validator("options")
    @classmethod
    def different(cls, options: list[str]) -> list[str]:
        if len(set(options)) != len(options):
            raise ValueError("Two answers are the same")
        return options

    @field_validator("answer")
    @classmethod
    def exists(cls, answer: int, info) -> int:
        if answer >= len(info.data.get("options", [])):
            raise ValueError("Mark which answer is right")
        return answer


class OwnLesson(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    module_id: str = Field(max_length=40)
    title: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=20000)
    source_title: str | None = Field(default=None, max_length=200)
    source_url: str | None = Field(default=None, max_length=500, pattern=r"^https?://\S+$")
    questions: list[OwnQuestion] = Field(min_length=1, max_length=20)


class SignOff(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    account_id: uuid.UUID
    skill_id: str = Field(max_length=80)
    shown_on: date
    note: str | None = Field(default=None, max_length=500)


class Draft(BaseModel):
    """The recipe as it stands in the editor."""

    ingredients: list[RecipeIngredientInput] = Field(max_length=80)
    style_name: str | None = Field(default=None, max_length=160)
    og: float | None = None
    abv: float | None = None
    srm: float | None = None
    ibu: float | None = None
    ferment_c: float | None = None
    water_target: bool = False


@router.get("")
def overview(db: Db, person: CurrentPerson) -> dict:
    return service.overview(db, person)


@router.get("/lessons/{lesson_id}")
def read_lesson(lesson_id: str, db: Db, person: CurrentPerson) -> dict:
    return service.lesson(db, person, lesson_id)


@router.get("/tests/{kind}/{subject}")
def start_test(kind: Kind, subject: str, db: Db, person: CurrentPerson) -> dict:
    return service.start_test(db, person, kind, subject)


@router.post("/tests/{kind}/{subject}", status_code=201)
def submit_test(kind: Kind, subject: str, command: Answers, db: Db, person: CurrentPerson) -> dict:
    return service.submit_test(db, person, kind, subject, command.answers)


@router.delete("/progress", status_code=204, response_class=Response)
def reset_progress(db: Db, person: CurrentPerson) -> None:
    service.reset_progress(db, person)


@router.get("/team")
def team(db: Db, person: CurrentPerson) -> list[dict]:
    return service.team(db, person)


@router.get("/skills")
def list_skills(db: Db, person: CurrentPerson, account_id: uuid.UUID | None = None) -> dict:
    return skills.listing(db, person, account_id)


@router.post("/sign-offs", status_code=201)
def sign_off(command: SignOff, db: Db, person: CurrentPerson) -> dict:
    return skills.sign_off(db, person, command)


@router.delete("/sign-offs/{sign_off_id}", status_code=204, response_class=Response)
def withdraw_sign_off(sign_off_id: uuid.UUID, db: Db, person: CurrentPerson) -> None:
    skills.withdraw(db, person, sign_off_id)


@router.post("/own-lessons", status_code=201)
def add_own_lesson(command: OwnLesson, db: Db, user: CurrentUser) -> dict:
    return service.save_own_lesson(db, user, command)


@router.get("/own-lessons/{lesson_id}")
def own_lesson(lesson_id: str, db: Db, user: CurrentUser) -> dict:
    return service.own_lesson(db, user, lesson_id)


@router.put("/own-lessons/{lesson_id}")
def change_own_lesson(lesson_id: str, command: OwnLesson, db: Db, user: CurrentUser) -> dict:
    return service.save_own_lesson(db, user, command, lesson_id)


@router.delete("/own-lessons/{lesson_id}", status_code=204, response_class=Response)
def delete_own_lesson(lesson_id: str, db: Db, user: CurrentUser) -> None:
    service.delete_own_lesson(db, user, lesson_id)


@router.get("/for/recipe-versions/{version_id}")
def lessons_for_version(
    version_id: uuid.UUID, db: Db, person: CurrentPerson, step: Step = "design"
) -> list[dict]:
    return links.for_version(db, person, version_id, step)


@router.get("/for/batches/{batch_id}")
def lessons_for_batch(
    batch_id: uuid.UUID, db: Db, person: CurrentPerson, step: Step | None = None
) -> list[dict]:
    return links.for_batch(db, person, batch_id, step)


@router.post("/for/draft")
def lessons_for_draft(command: Draft, db: Db, person: CurrentPerson) -> list[dict]:
    return links.for_draft(db, person, command)
