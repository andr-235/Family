from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Self
from uuid import UUID

from app.models.album import Album
from app.models.post import Post
from app.models.post_like import LikeType


@dataclass(frozen=True, slots=True)
class PhotoView:
    id: UUID
    position: int
    content_type: str
    sha256: str | None


@dataclass(frozen=True, slots=True)
class VideoView:
    id: UUID
    content_type: str
    size_bytes: int
    duration_ms: int


@dataclass(slots=True)
class PostView:
    id: UUID
    author_id: UUID
    text: str | None
    created_at: datetime
    event_date: date | None
    updated_at: datetime | None
    attachments: list[PhotoView | VideoView]
    like: LikeType | None
    pinned: bool
    is_favorite: bool
    is_new: bool
    unread_comment_id: UUID | None
    album_id: UUID | None = None
    comment_ids: list[UUID] = field(default_factory=list)

    @classmethod
    def from_post(
        cls,
        post: Post,
        *,
        unread_comment_id: UUID | None = None,
        is_favorite: bool = False,
        is_new: bool = False,
        album_id: UUID | None = None,
        comment_ids: list[UUID] | None = None,
        digests: dict[UUID, str] | None = None,
    ) -> Self:
        attachments: list[PhotoView | VideoView] = [
            PhotoView(
                photo.id,
                photo.position,
                photo.content_type,
                digests.get(photo.id, photo.sha256) if digests else photo.sha256,
            )
            for photo in post.photos
        ]
        if (
            post.video_key is not None
            and post.video_content_type is not None
            and post.video_size_bytes is not None
            and post.video_duration_ms is not None
        ):
            attachments.append(
                VideoView(
                    post.video_key,
                    post.video_content_type,
                    post.video_size_bytes,
                    post.video_duration_ms,
                )
            )
        return cls(
            id=post.id,
            author_id=post.author_id,
            text=post.text,
            created_at=post.created_at,
            event_date=post.event_date,
            updated_at=post.updated_at,
            attachments=attachments,
            like=post.likes[0].type if post.likes else None,
            pinned=post.pinned is True,
            is_favorite=is_favorite,
            is_new=is_new,
            unread_comment_id=unread_comment_id,
            album_id=album_id,
            comment_ids=comment_ids if comment_ids is not None else [],
        )


@dataclass(slots=True)
class PostsPage:
    items: list[PostView]
    limit: int
    offset: int | None = None
    next_offset: int | None = None
    next_cursor: str | None = None
    albums_by_post: dict[UUID, Album] | None = None

    @classmethod
    def from_posts(
        cls,
        posts: list[Post],
        *,
        limit: int,
        offset: int | None = None,
        next_offset: int | None = None,
        next_cursor: str | None = None,
        unread: dict[UUID, UUID] | None = None,
        favorite_ids: set[UUID] | None = None,
        new_ids: set[UUID] | None = None,
        digests: dict[UUID, str] | None = None,
        albums_by_post: dict[UUID, Album] | None = None,
    ) -> Self:
        return cls(
            items=[
                PostView.from_post(
                    post,
                    unread_comment_id=unread.get(post.id) if unread else None,
                    is_favorite=favorite_ids is not None and post.id in favorite_ids,
                    is_new=new_ids is not None and post.id in new_ids,
                    digests=digests,
                )
                for post in posts
            ],
            limit=limit,
            offset=offset,
            next_offset=next_offset,
            next_cursor=next_cursor,
            albums_by_post=albums_by_post or None,
        )


@dataclass(frozen=True, slots=True)
class SearchHit:
    id: UUID
    text: str | None
    event_date: date | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SearchResults:
    items: list[SearchHit]
    limit: int
    offset: int
    next_offset: int | None
    has_more: bool
