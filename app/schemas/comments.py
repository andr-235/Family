from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, StringConstraints

from app.schemas.pagination import OffsetPage, OffsetQuery


class CommentListQuery(OffsetQuery):
    post_id: UUID


class CommentEdit(BaseModel):
    text: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=1000, pattern=r"^[^\x00]+$"
        ),
    ]


class CommentCreate(CommentEdit):
    post_id: UUID
    reply_to_id: UUID | None = None


class CommentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_id: UUID
    text: str
    created_at: AwareDatetime
    reply_to_id: UUID | None


class CommentsPage(OffsetPage):
    items: list[CommentResponse]
