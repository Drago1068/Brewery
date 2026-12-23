"""Breweries and the people who can open them. Only the app's owner can use these."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends

from brewing_api.application import accounts as service
from brewing_api.application.auth import SignedIn
from brewing_api.presentation.dependencies import CurrentSignIn, Db
from brewing_api.presentation.schemas import (
    AccessResponse,
    AccountCreate,
    AccountUpdate,
    BreweryCreate,
)

router = APIRouter(prefix="/access", tags=["identity"])


def _admin(signed_in: CurrentSignIn) -> SignedIn:
    service.require_admin(signed_in)
    return signed_in


Admin = Annotated[SignedIn, Depends(_admin)]


@router.get("", response_model=AccessResponse)
def access(_admin: Admin, db: Db) -> dict:
    return service.access(db)


@router.post("/breweries", response_model=AccessResponse, status_code=201)
def create_brewery(command: BreweryCreate, admin: Admin, db: Db) -> dict:
    return service.create_brewery(db, admin, command)


@router.post("/accounts", response_model=AccessResponse, status_code=201)
def create_account(command: AccountCreate, admin: Admin, db: Db) -> dict:
    return service.create_account(db, admin, command)


@router.patch("/accounts/{account_id}", response_model=AccessResponse)
def update_account(account_id: uuid.UUID, command: AccountUpdate, admin: Admin, db: Db) -> dict:
    return service.update_account(db, admin, account_id, command)
