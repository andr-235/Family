from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, SecretStr


class AccountCreate(BaseModel):
    login: Annotated[str, Field(min_length=1)]
    password: Annotated[SecretStr, Field(min_length=1)]


class AccountResponse(BaseModel):
    id: UUID
    login: str
    role: Literal["owner", "member"]
    created_at: AwareDatetime
