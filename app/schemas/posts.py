from datetime import date
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, StrictInt, TypeAdapter

from app.schemas.albums import AlbumResponse
from app.schemas.pagination import OffsetPage


class ExistingPhoto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID


class NewPhoto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload: StrictInt


photo_order_adapter = TypeAdapter(list[ExistingPhoto | NewPhoto])


class PhotoResponse(BaseModel):
    id: UUID
    position: int
    url: str
    sha256: str | None = None
    content_type: str


class VideoResponse(BaseModel):
    id: UUID
    url: str
    content_type: str
    size_bytes: int
    duration_ms: int


class PostResponse(BaseModel):
    id: UUID
    author_id: UUID
    text: str | None
    created_at: AwareDatetime
    event_date: date | None
    updated_at: AwareDatetime | None
    photos: list[PhotoResponse]
    video: VideoResponse | None = None
    hearted: bool
    pinned: bool
    unread_comment_id: UUID | None = None


class FeedResponse(OffsetPage):
    items: list[PostResponse]


class FeedWithAlbumsResponse(FeedResponse):
    albums_by_post: dict[UUID, AlbumResponse] | None = None


class CursorFeedResponse(BaseModel):
    items: list[PostResponse]
    limit: int
    next_cursor: str | None
    albums_by_post: dict[UUID, AlbumResponse] | None = None


class DeletedPostResponse(BaseModel):
    id: UUID
    text: str | None
    deleted_at: AwareDatetime
    restore_until: AwareDatetime
    photo_count: int


class DeletedPostsResponse(BaseModel):
    items: list[DeletedPostResponse]
