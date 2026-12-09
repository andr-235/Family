from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints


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
    id: UUID
    display_name: str
    avatar_revision: UUID | None
