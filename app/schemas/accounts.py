from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
)


class AccountCreate(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    login: Annotated[str, Field(min_length=1)]
    password: Annotated[SecretStr, Field(min_length=1)]

    @field_validator("login", "password")
    @classmethod
    def reject_blank(cls, value: str | SecretStr) -> str | SecretStr:
        text = value.get_secret_value() if isinstance(value, SecretStr) else value
        if not text.strip():
            raise ValueError("Поле не должно быть пустым.")
        return value


class AccountResponse(BaseModel):
    id: UUID
    login: str
    role: Literal["owner", "member"]
    created_at: AwareDatetime
