from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AttachmentRef(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["photo", "video"]
    id: UUID = Field(strict=False)
