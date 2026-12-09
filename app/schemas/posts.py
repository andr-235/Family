from datetime import UTC, date, datetime
from typing import Annotated, Literal, Self, TypedDict
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from app.core.post_limits import MAX_PHOTOS
from app.models.post_like import LikeType
from app.schemas.albums import AlbumResponse
from app.schemas.pagination import OffsetPage, OffsetQuery
from app.schemas.photos import PhotoResponse
from app.schemas.videos import VideoResponse
from app.services.post_views import PhotoView, VideoView


def _parse_calendar_date(value: object) -> object:
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            pass
        else:
            if parsed.isoformat() == value:
                return parsed
    raise ValueError("Ожидается календарная дата в формате YYYY-MM-DD.")


CalendarDate = Annotated[date, BeforeValidator(_parse_calendar_date)]


class SearchQuery(OffsetQuery):
    model_config = ConfigDict(extra="forbid")

    q: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=120, pattern=r"^[^\x00]*$"),
    ] = ""
    date_from: CalendarDate | None = None
    date_to: CalendarDate | None = None
    album_id: UUID | None = None
    limit: int = Field(default=20, ge=1, le=50)

    @model_validator(mode="after")
    def check_filters(self) -> Self:
        if not (self.q or self.date_from or self.date_to or self.album_id):
            raise ValueError("Укажи слово, дату или альбом.")
        if len(self.q.split()) > 8:
            raise ValueError("Введи не больше восьми слов.")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Начало периода не может быть позже его окончания.")
        return self


class SearchItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    text: str | None
    event_date: date | None
    created_at: AwareDatetime


class SearchPage(OffsetPage):
    model_config = ConfigDict(from_attributes=True)

    items: list[SearchItem]
    has_more: bool


class FeedQuery(OffsetQuery):
    pin_first: bool = False
    day: CalendarDate | None = None
    pagination: Literal["offset", "cursor"] = "offset"
    cursor: str | None = Field(
        default=None, min_length=1, max_length=512, pattern=r"^[A-Za-z0-9_-]+$"
    )


class AttachmentRef(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    type: Literal["photo", "video"]
    id: UUID = Field(strict=False)


def _split_attachments(
    attachments: list[AttachmentRef],
) -> tuple[list[UUID], list[UUID]]:
    photos = [item.id for item in attachments if item.type == "photo"]
    videos = [item.id for item in attachments if item.type == "video"]
    return photos, videos


class PostCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    text: str | None = None
    event_date: CalendarDate | None = None
    attachments: list[AttachmentRef] = Field(
        default_factory=list, max_length=MAX_PHOTOS + 1
    )

    @field_validator("attachments")
    @classmethod
    def validate_attachments(
        cls, attachments: list[AttachmentRef]
    ) -> list[AttachmentRef]:
        photos, videos = _split_attachments(attachments)
        if (
            len(photos) > MAX_PHOTOS
            or len(photos) != len(set(photos))
            or len(videos) > 1
        ):
            raise PydanticCustomError(
                "post_attachments", "Не больше 10 разных фото и одного видео."
            )
        return attachments

    def attachment_ids(self) -> tuple[list[UUID], UUID | None]:
        photos, videos = _split_attachments(self.attachments)
        return photos, videos[0] if videos else None


class PostChanges(TypedDict):
    text: str | None
    photo_ids: list[UUID] | None
    video_id: UUID | None
    event_date: date | None
    update_event_date: bool
    album_id: UUID | None
    update_album: bool


class PostEdit(PostCreate):
    album_id: UUID | None = Field(default=None, strict=False)

    def changes(self) -> PostChanges:
        fields = self.model_fields_set
        photos, video = self.attachment_ids()
        return {
            "text": self.text,
            "photo_ids": photos if "attachments" in fields else None,
            "video_id": video,
            "event_date": self.event_date,
            "update_event_date": "event_date" in fields,
            "album_id": self.album_id,
            "update_album": "album_id" in fields,
        }


class PostPinUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    enabled: bool


class PhotoAttachment(BaseModel):
    type: Literal["photo"]
    photo: PhotoResponse


class VideoAttachment(BaseModel):
    type: Literal["video"]
    video: VideoResponse


PostAttachment = Annotated[
    PhotoAttachment | VideoAttachment, Field(discriminator="type")
]


class PostResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    author_id: UUID
    text: str | None
    created_at: AwareDatetime
    event_date: date | None
    updated_at: AwareDatetime | None
    attachments: list[PostAttachment]
    like: LikeType | None
    pinned: bool
    is_favorite: bool
    is_new: bool = False
    unread_comment_id: UUID | None = None

    @field_validator("created_at", "updated_at")
    @classmethod
    def dates_in_utc(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(UTC) if value is not None else None

    @field_validator("attachments", mode="before")
    @classmethod
    def media_with_urls(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        result = []
        for media in value:
            if isinstance(media, PhotoView):
                result.append(
                    PhotoAttachment(
                        type="photo",
                        photo=PhotoResponse(
                            id=media.id,
                            position=media.position,
                            content_type=media.content_type,
                            sha256=media.sha256,
                            url=f"/api/v1/photos/{media.id}",
                        ),
                    )
                )
            elif isinstance(media, VideoView):
                result.append(
                    VideoAttachment(
                        type="video",
                        video=VideoResponse(
                            id=media.id,
                            content_type=media.content_type,
                            size_bytes=media.size_bytes,
                            duration_ms=media.duration_ms,
                            url=f"/api/v1/videos/{media.id}",
                        ),
                    )
                )
            else:
                result.append(media)
        return result


class PostDetailResponse(PostResponse):
    album_id: UUID | None
    comment_ids: list[UUID]


class FeedResponse(OffsetPage):
    model_config = ConfigDict(from_attributes=True)

    items: list[PostResponse]


class FeedWithAlbumsResponse(FeedResponse):
    albums_by_post: dict[UUID, AlbumResponse] | None = Field(
        default=None, exclude_if=lambda albums: albums is None
    )


class CursorFeedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    items: list[PostResponse]
    limit: int
    next_cursor: str | None
    albums_by_post: dict[UUID, AlbumResponse] | None = Field(
        default=None, exclude_if=lambda albums: albums is None
    )
