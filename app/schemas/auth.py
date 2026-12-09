from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr

from app.schemas.accounts import NonBlankPassword


class LoginRequest(BaseModel):
    login: Annotated[str, Field(min_length=1)]
    password: Annotated[SecretStr, Field(min_length=1)]


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: AwareDatetime


class ChangePasswordRequest(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    current_password: NonBlankPassword
    new_password: NonBlankPassword


class ActiveSessionResponse(BaseModel):
    id: UUID
    created_at: AwareDatetime
    expires_at: AwareDatetime
    current: bool
