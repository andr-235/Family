import re
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID, uuid4

from app.core.post_limits import MAX_PHOTOS
from app.core.utils.pagination import slice_offset_page
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.comments import CommentsRepository
from app.repositories.posts import PostsRepository
from app.services.albums import AlbumsService
from app.services.errors import (
    InvalidPostError,
    PostForbiddenError,
    PostNotFoundError,
)
from app.services.feed_cursor import FeedCursor
from app.services.photos import PhotosService
from app.services.post_views import PostsPage, PostView, SearchHit, SearchResults
from app.services.videos import VideosService


def _search_excerpt(text: str | None, pattern: re.Pattern[str] | None) -> str | None:
    limit = 150
    if text is None or len(text) <= limit:
        return text
    match = pattern.search(text) if pattern is not None else None
    start = max(0, match.start() - 28) if match is not None else 0
    start = min(start, len(text) - (limit - 1))
    prefix = "…" if start else ""
    end = start + limit - len(prefix)
    if end >= len(text):
        return prefix + text[start:]
    return prefix + text[start : end - 1] + "…"


class PostsService:
    def __init__(
        self,
        posts: PostsRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
        photos: PhotosService,
        videos: VideosService,
        albums: AlbumsService,
        comments: CommentsRepository,
    ) -> None:
        self.posts = posts
        self.begin = begin
        self.photos = photos
        self.videos = videos
        self.albums = albums
        self.comments = comments

    async def search(
        self,
        *,
        q: str,
        date_from: date | None,
        date_to: date | None,
        album_id: UUID | None,
        limit: int,
        offset: int,
    ) -> SearchResults:
        terms = q.split()
        rows = await self.posts.search(
            terms=terms,
            date_from=date_from,
            date_to=date_to,
            album_id=album_id,
            limit=limit + 1,
            offset=offset,
        )
        rows, next_offset = slice_offset_page(rows, limit, offset)
        pattern = (
            re.compile("|".join(map(re.escape, terms)), re.IGNORECASE)
            if terms
            else None
        )
        return SearchResults(
            items=[
                SearchHit(
                    id=post_id,
                    text=_search_excerpt(text, pattern),
                    event_date=event_date,
                    created_at=created_at.astimezone(UTC),
                )
                for post_id, text, event_date, created_at in rows
            ],
            limit=limit,
            offset=offset,
            has_more=next_offset is not None,
            next_offset=next_offset,
        )

    async def get_page(
        self,
        reader_id: UUID,
        *,
        limit: int,
        offset: int = 0,
        pin_first: bool = False,
        pagination: Literal["offset", "cursor"] = "offset",
        cursor: str | None = None,
        day: date | None = None,
        seen_through: datetime | None = None,
    ) -> PostsPage:
        use_cursor = pagination == "cursor"
        if day is not None and (use_cursor or cursor is not None or pin_first):
            raise InvalidPostError(
                "Фильтр «В этот день» использует limit и offset."  # pragma: no mutate
            )
        if (cursor is not None and not use_cursor) or (use_cursor and offset):
            raise InvalidPostError(
                "Курсор доступен только для основной ленты."  # pragma: no mutate
            )

        next_cursor = None
        next_offset = None
        if use_cursor:
            posts, next_cursor = await self.list_cursor(limit, cursor)
        else:
            posts = (
                await self.posts.list_memories(day, limit + 1, offset)
                if day is not None
                else await self.posts.list_visible(
                    limit + 1, offset, pin_first=pin_first
                )
            )
            posts, next_offset = slice_offset_page(posts, limit, offset)

        unread = await self.unread_comments(posts, reader_id)
        albums = (
            await self.posts.list_post_albums([post.id for post in posts])
            if day is None
            else None
        )
        favorites = await self.favorite_ids(posts, reader_id)
        new_ids = (
            {
                post.id
                for post in posts
                if post.author_id != reader_id and post.created_at > seen_through
            }
            if day is None and seen_through is not None
            else None
        )
        return PostsPage.from_posts(
            posts,
            limit=limit,
            offset=None if use_cursor else offset,
            next_offset=next_offset,
            next_cursor=next_cursor,
            unread=unread,
            favorite_ids=favorites,
            new_ids=new_ids,
            albums_by_post=albums,
        )

    async def list_cursor(
        self, limit: int, token: str | None
    ) -> tuple[list[Post], str | None]:
        try:
            cursor = (
                FeedCursor.decode(token)
                if token is not None
                else FeedCursor(snapshot=datetime.now(UTC))
            )
        except ValueError:
            raise InvalidPostError(
                "Некорректный курсор ленты."  # pragma: no mutate
            ) from None

        rows = await self.posts.list_visible_cursor(
            limit + 1,
            snapshot=cursor.snapshot,
            after=cursor.after,
            pinned_id=cursor.pinned_id,
            first=token is None,
        )
        posts = rows[:limit]
        if len(rows) <= limit:
            return posts, None

        # A pin can change between requests: exclude only the row already promoted.
        if token is None and posts[0].pinned:
            cursor.pinned_id = posts[0].id
        last = posts[-1]
        if last.id != cursor.pinned_id:
            cursor.after = (last.created_at.astimezone(UTC), last.id)
        return posts, cursor.encode()

    async def unread_comments(
        self, posts: list[Post], reader_id: UUID
    ) -> dict[UUID, UUID]:
        return await self.posts.unread_comments([post.id for post in posts], reader_id)

    async def favorite_ids(self, posts: list[Post], reader_id: UUID) -> set[UUID]:
        return await self.posts.favorite_ids([post.id for post in posts], reader_id)

    async def _details_for(self, post: Post, reader_id: UUID) -> PostView:
        unread = await self.unread_comments([post], reader_id)
        return PostView.from_post(
            post,
            unread_comment_id=unread.get(post.id),
            album_id=await self.albums.get_assignment(post.id),
            comment_ids=await self.comments.list_ids(post.id),
            is_favorite=post.id in await self.favorite_ids([post], reader_id),
        )

    async def get(self, post_id: UUID, reader_id: UUID) -> PostView:
        post = await self.posts.get_visible(post_id)
        if post is None:
            raise PostNotFoundError
        return await self._details_for(post, reader_id)

    async def create(
        self,
        author_id: UUID,
        text: str | None,
        photo_ids: list[UUID],
        *,
        event_date: date | None = None,
        video_id: UUID | None = None,
    ) -> PostView:
        text = _post_text(text)
        _validate_content(text, len(photo_ids), video_id is not None)
        post = Post(
            id=uuid4(),
            author_id=author_id,
            text=text,
            event_date=event_date,
            likes=[],
            created_at=datetime.now(UTC),
        )
        async with self.begin():
            post.photos, _ = await self.photos.replace_attachments(
                author_id, photo_ids, []
            )
            if video_id is not None:
                await self.videos.update_attachment(post, author_id, video_id)
            self.posts.add(post)
        return PostView.from_post(post)

    async def edit(
        self,
        post_id: UUID,
        author_id: UUID,
        text: str | None,
        photo_ids: list[UUID] | None,
        *,
        event_date: date | None = None,
        update_event_date: bool = False,
        video_id: UUID | None = None,
        album_id: UUID | None = None,
        update_album: bool = False,
    ) -> PostView:
        removed: list[PostPhoto] = []
        old_video_key: UUID | None = None
        async with self.begin():
            post = await self._lock_owned(post_id, author_id)
            old_video_size = post.video_size_bytes
            if update_album:
                await self.albums.assign_locked_post(post_id, album_id)
            next_text = post.text if text is None else _post_text(text)
            if photo_ids is None:
                _validate_content(
                    next_text, len(post.photos), post.video_key is not None
                )
            else:
                _validate_content(next_text, len(photo_ids), video_id is not None)
                post.photos, removed = await self.photos.replace_attachments(
                    author_id, photo_ids, post.photos
                )
                if video_id != post.video_key:
                    old_video_key = await self.videos.update_attachment(
                        post, author_id, video_id
                    )
            post.text = next_text
            if update_event_date:
                post.event_date = event_date
            if (
                not update_album
                or text is not None
                or photo_ids is not None
                or update_event_date
            ):
                post.updated_at = datetime.now(UTC)
            detached = {
                photo.storage_key: (photo.size_bytes, False) for photo in removed
            }
            if old_video_key is not None:
                detached[old_video_key] = (old_video_size or 0, True)
            if detached:
                self.posts.queue_media_cleanup(detached, datetime.now(UTC))
            result = await self._details_for(post, author_id)

        # File removal is idempotent. Keep the queue until maintenance confirms it,
        # including if the worker stops between the commit and this attempt.
        if removed:
            await self.photos.remove_post_files(removed)
        if old_video_key is not None:
            await self.videos.remove_file(old_video_key)
        return result

    async def delete(self, post_id: UUID, author_id: UUID) -> None:
        # Commit invisibility before removing files, so failed cleanup can be retried.
        async with self.begin():
            post = await self._lock_owned(post_id, author_id)
            post.deleted_at = datetime.now(UTC)
            post.pinned = False

        async with self.begin():
            pending = await self.posts.get_for_update(post_id)
            if pending is not None and pending.deleted_at is not None:
                await self._purge(pending)

    async def set_pin(self, post_id: UUID, *, enabled: bool) -> None:
        async with self.begin():
            await self.posts.lock_feed_pin()
            post = await self._lock_visible(post_id)
            if enabled:
                await self.posts.clear_other_pin(post_id)
            post.pinned = enabled

    async def purge_deleted(self, limit: int = 50) -> int:
        async with self.begin():
            deleted = 0
            for post in await self.posts.lock_pending_deletions(limit):
                if await self._purge(post):
                    deleted += 1
            return deleted

    async def _purge(self, post: Post) -> bool:
        photos_removed = await self.photos.remove_post_files(post.photos)
        video_removed = post.video_key is None or await self.videos.remove_file(
            post.video_key
        )
        if photos_removed and video_removed:
            await self.posts.remove(post)
            return True
        return False

    async def _lock_owned(self, post_id: UUID, author_id: UUID) -> Post:
        post = await self._lock_visible(post_id)
        if post.author_id != author_id:
            raise PostForbiddenError
        return post

    async def _lock_visible(self, post_id: UUID) -> Post:
        post = await self.posts.get_for_update(post_id)
        if post is None or post.deleted_at is not None:
            raise PostNotFoundError
        return post


def _post_text(text: str | None) -> str | None:
    if text is None or not text.strip():
        return None
    if "\x00" in text:
        raise InvalidPostError(
            "Текст не может содержать нулевой символ."  # pragma: no mutate
        )
    return text


def _validate_content(text: str | None, photo_count: int, has_video: bool) -> None:
    if photo_count > MAX_PHOTOS:
        raise InvalidPostError(
            "Не больше 10 фотографий в посте."  # pragma: no mutate
        )
    if not text and not photo_count and not has_video:
        raise InvalidPostError(
            "Добавь текст, фотографию или видео."  # pragma: no mutate
        )
