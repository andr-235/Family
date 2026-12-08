from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, SecretStr


class LoginRequest(BaseModel):
    login: Annotated[str, Field(min_length=1)]
    password: Annotated[SecretStr, Field(min_length=1)]


class LoginResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_at: AwareDatetime
