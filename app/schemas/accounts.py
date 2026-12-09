from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StrictBool,
    StringConstraints,
    field_validator,
)


def _validate_nonblank_password(value: SecretStr) -> SecretStr:
    if not value.get_secret_value().strip():
        raise ValueError("Поле не должно быть пустым.")
    return value


LoginName = Annotated[str, Field(min_length=1, pattern=r"^[^\x00]+$")]


NonBlankPassword = Annotated[
    SecretStr,
    Field(min_length=1),
    AfterValidator(_validate_nonblank_password),
]


class AccountCreate(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    login: LoginName
    password: NonBlankPassword

    @field_validator("login")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Поле не должно быть пустым.")
        return value


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    login: str
    role: Literal["owner", "member"]
    created_at: AwareDatetime


class FavoriteUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    saved: StrictBool


class ProfileName(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True,
                min_length=1,
                max_length=60,
                pattern=r"^[^\x00-\x1f\x7f]+$",
            ),
        ]
        | None
    )


class ProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    display_name: str
    avatar_revision: UUID | None


class StorageUsageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    photos_bytes: int
    videos_bytes: int
    total_bytes: int
    pending_cleanup_bytes: int


class MarkPostsSeen(BaseModel):
    through_post_id: UUID
