from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, StringConstraints


class CommentEdit(BaseModel):
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


class CommentCreate(CommentEdit):
    reply_to_id: UUID | None = None


class CommentResponse(BaseModel):
    id: UUID
    author_id: UUID
    text: str
    created_at: AwareDatetime
    reply_to_id: UUID | None
