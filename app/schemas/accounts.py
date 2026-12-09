from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
)


def _validate_nonblank_password(value: SecretStr) -> SecretStr:
    if not value.get_secret_value().strip():
        raise ValueError("Поле не должно быть пустым.")
    return value


NonBlankPassword = Annotated[
    SecretStr, Field(min_length=1), AfterValidator(_validate_nonblank_password)
]


class AccountCreate(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    login: Annotated[str, Field(min_length=1)]
    password: NonBlankPassword

    @field_validator("login")
    @classmethod
    def reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Поле не должно быть пустым.")
        return value


class AccountResponse(BaseModel):
    id: UUID
    login: str
    role: Literal["owner", "member"]
    created_at: AwareDatetime
