from uuid import UUID

from pydantic import AwareDatetime, BaseModel


class NewPostItem(BaseModel):
    id: UUID
    text: str | None
    created_at: AwareDatetime


class UnreadCommentItem(BaseModel):
    post_id: UUID
    id: UUID
    text: str
    created_at: AwareDatetime


class WhatsNewResponse(BaseModel):
    posts: list[NewPostItem]
    comments: list[UnreadCommentItem]


class MarkPostsSeen(BaseModel):
    through_post_id: UUID
