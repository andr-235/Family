from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr

from app.schemas.accounts import LoginName, NonBlankPassword


class LoginRequest(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    login: LoginName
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
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: AwareDatetime
    expires_at: AwareDatetime
    current: bool
