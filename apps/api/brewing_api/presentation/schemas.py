import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class BreweryRef(BaseModel):
    id: uuid.UUID
    name: str | None


class MeResponse(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str | None
    is_admin: bool
    is_reviewer: bool
    can_sign_off: bool
    # The open brewery.
    brewery_id: uuid.UUID
    brewery_name: str | None
    brewery_logo_version: str | None
    # Every brewery this person can open.
    breweries: list[BreweryRef]


SignInName = Annotated[str, StringConstraints(min_length=2, max_length=120)]
DisplayName = Annotated[str, StringConstraints(max_length=120)]
# Passwords keep their spaces, so they opt out of the models' whitespace stripping.
NewPassword = Annotated[
    str, StringConstraints(min_length=12, max_length=256, strip_whitespace=False)
]
Password = Annotated[str, StringConstraints(min_length=1, max_length=256, strip_whitespace=False)]


class ProfileUpdate(BaseModel):
    """Only the fields that are sent change."""

    model_config = ConfigDict(str_strip_whitespace=True)
    brewery_name: str | None = Field(default=None, max_length=60)
    display_name: DisplayName | None = None


class SignInUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    current_password: Password
    username: SignInName | None = None
    new_password: NewPassword | None = None


class OpenBrewery(BaseModel):
    brewery_id: uuid.UUID


class BreweryCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=60)
    include_me: bool = True


class AccountCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    username: SignInName
    display_name: DisplayName | None = None
    password: NewPassword
    is_reviewer: bool = False
    can_sign_off: bool = False
    brewery_ids: list[uuid.UUID] = Field(min_length=1)


class AccountUpdate(BaseModel):
    brewery_ids: list[uuid.UUID] | None = Field(default=None, min_length=1)
    is_active: bool | None = None
    is_reviewer: bool | None = None
    can_sign_off: bool | None = None
    new_password: NewPassword | None = None


class AccountResponse(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str | None
    is_admin: bool
    is_reviewer: bool
    can_sign_off: bool
    is_active: bool
    brewery_ids: list[uuid.UUID]


class AccessResponse(BaseModel):
    breweries: list[BreweryRef]
    accounts: list[AccountResponse]


class RecipeCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    target_mash_temperature: Decimal = Field(ge=100, le=180, decimal_places=2)
    target_mash_ph: Decimal = Field(ge=0, le=14, decimal_places=2)
    mash_ph_tolerance: Decimal = Field(ge=0, le=2, decimal_places=2)
    target_mash_gravity: Decimal = Field(ge=Decimal("1.000"), le=Decimal("1.200"), decimal_places=3)
    mash_gravity_tolerance: Decimal = Field(ge=0, le=Decimal("0.100"), decimal_places=3)
    planned_mash_duration_minutes: int = Field(ge=1, le=240)


class RecipeResponse(BaseModel):
    id: uuid.UUID
    name: str
    version_id: uuid.UUID
    version_number: int
    target_mash_temperature: Decimal | None
    mash_temperature_unit: str
    target_mash_ph: Decimal | None
    mash_ph_tolerance: Decimal
    target_mash_gravity: Decimal | None
    mash_gravity_tolerance: Decimal
    planned_mash_duration_minutes: int
    # Recipe list columns (BeerSmith "My Recipes" style); empty when not known.
    style_name: str | None = None
    batch_size_liters: Decimal | None = None
    og: str | None = None
    fg: str | None = None
    abv_percent: str | None = None
    ibu: str | None = None
    color_srm: str | None = None
    version_count: int = 1
    updated_at: datetime | None = None
    folder: str | None = None
    # Average stars of its scored batches (see recipe_rating); None when nothing is scored.
    rating: float | None = None
    rated_batches: int = 0


class BrewSessionCreate(BaseModel):
    recipe_version_id: uuid.UUID
    operation_id: str = Field(min_length=1, max_length=64)
    plan_preview_hash: str | None = None
    addition_repeat_declarations: list[dict] | None = None


class MeasurementCreate(BaseModel):
    measurement_type: str
    value: Decimal
    unit: str
    measured_at: datetime | None = None
    note: str | None = Field(default=None, max_length=2000)
    instrument: str | None = Field(default=None, max_length=160)
    entry_method: Literal["MANUAL", "VOICE_CONFIRMED"] = "MANUAL"
    operation_id: str = Field(min_length=1, max_length=64)
    late_entry_reason: str | None = Field(default=None, max_length=1000)
    method: str | None = Field(default=None, max_length=32)
    sample_temperature_c: Decimal | None = None
    temperature_compensated: bool | None = None
    vessel: str | None = Field(default=None, max_length=40)
    raw_value: Decimal | None = None
    raw_unit: str | None = Field(default=None, max_length=16)
    conversion_model_id: str | None = Field(default=None, max_length=80)

    def model_post_init(self, __context: object) -> None:
        if self.measurement_type == "MASH_PH" and not Decimal("0") <= self.value <= Decimal("14"):
            raise ValueError("Mash pH must be between 0 and 14")
        gravity_types = {
            "MASH_GRAVITY",
            "POST_MASH_GRAVITY",
            "PRE_BOIL_GRAVITY",
            "ORIGINAL_GRAVITY",
        }
        if self.measurement_type == "MASH_GRAVITY":
            gravity_is_valid = Decimal("1.000") <= self.value <= Decimal("1.200")
            if not gravity_is_valid:
                raise ValueError("Mash gravity must be between 1.000 and 1.200 SG")
        elif self.measurement_type in gravity_types:
            gravity_is_valid = Decimal("0.900") <= self.value <= Decimal("1.300")
            if not gravity_is_valid:
                raise ValueError("Gravity must be between 0.900 and 1.300 SG")
        if self.measurement_type in {
            "MASH_IN_TEMPERATURE",
            "MASH_REST_TEMPERATURE",
            "KNOCKOUT_TEMPERATURE",
            "PITCH_TEMPERATURE",
        } and not Decimal("-10") <= self.value <= Decimal("120"):
            raise ValueError("Temperature must be between -10 and 120 degC")
        if self.measurement_type in {"PRE_BOIL_VOLUME", "KNOCKOUT_VOLUME"} and self.value <= 0:
            raise ValueError("Volume must be greater than 0 L")


class IdStatusResponse(BaseModel):
    id: uuid.UUID
    status: str
