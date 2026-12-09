import asyncio
from collections.abc import Callable, Iterable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import BinaryIO, Literal
from uuid import UUID, uuid4

from sqlalchemy.exc import DBAPIError

from app.infrastructure.photo_storage import PhotoStorage, StoredPhoto
from app.infrastructure.photo_zip import write_photo_zip
from app.infrastructure.video_storage import StoredVideo, save_video
from app.models.album import Album
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.posts import PostsRepository
from app.services.errors import (
    InvalidPostError,
    OwnPostHeartError,
    PostAlreadyActiveError,
    PostForbiddenError,
    PostNotFoundError,
    PostRestoreExpiredError,
)
from app.services.feed_cursor import FeedCursor

MAX_PHOTOS = 10
RESTORE_WINDOW = timedelta(days=7)


class PostsService:
    def __init__(
        self,
        posts: PostsRepository,
        storage: PhotoStorage,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.posts = posts
        self.storage = storage
        self.begin = begin

    async def list(
        self, limit: int, offset: int, *, pin_first: bool = False
    ) -> list[Post]:
        return await self.posts.list_visible(limit, offset, pin_first=pin_first)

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
            raise InvalidPostError("Некорректный курсор ленты.") from None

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

    async def archive(
        self, limit: int, offset: int, *, month: str | None = None
    ) -> tuple[list[Post], dict[UUID, str]]:
        async with self.begin():
            posts = await self.posts.list_archive(limit, offset, month=month)
            missing = {
                photo.id: photo.storage_key
                for post in posts
                for photo in post.photos
                if photo.sha256 is None
            }
            digests = (
                await asyncio.to_thread(self.storage.fingerprints, missing)
                if missing
                else {}
            )
            if digests:
                await self.posts.save_photo_digests(digests)
        return posts, digests

    async def memories(self, day: date, limit: int, offset: int) -> list[Post]:
        return await self.posts.list_memories(day, limit, offset)

    async def albums_for_posts(self, posts: list[Post]) -> dict[UUID, Album]:
        return await self.posts.list_post_albums([post.id for post in posts])

    async def unread_comments(
        self, posts: list[Post], reader_id: UUID
    ) -> dict[UUID, UUID]:
        return await self.posts.unread_comments([post.id for post in posts], reader_id)

    async def get(self, post_id: UUID) -> Post:
        post = await self.posts.get_visible(post_id)
        if post is None:
            raise PostNotFoundError
        return post

    async def create(
        self,
        author_id: UUID,
        text: str | None,
        uploads: list[BinaryIO],
        *,
        event_date: date | None = None,
        video: BinaryIO | None = None,
    ) -> Post:
        text = _post_text(text)
        _validate_content(text, len(uploads), video is not None)
        post = Post(
            id=uuid4(),
            author_id=author_id,
            text=text,
            event_date=event_date,
            created_at=datetime.now(UTC),
        )
        stored = await asyncio.to_thread(self.storage.save, uploads)
        video_key: UUID | None = None
        try:
            if video is not None:
                saved = await asyncio.to_thread(save_video, self.storage, video)
                video_key = saved.key
                _set_video(post, saved)
            async with self.begin():
                post.photos = [
                    _new_photo(photo, position)
                    for position, photo in enumerate(stored, start=1)
                ]
                self.posts.add(post)
        except Exception as exc:
            await self._discard_failed_uploads(stored, video_key, exc)
            raise
        return post

    async def edit(
        self,
        post_id: UUID,
        author_id: UUID,
        text: str | None,
        order: list[UUID | int] | None,
        uploads: list[BinaryIO],
        *,
        event_date: date | Literal[""] | None = None,
        video: BinaryIO | None = None,
        remove_video: bool = False,
    ) -> Post:
        if video is not None and remove_video:
            raise InvalidPostError("Нельзя одновременно загрузить и удалить видео.")
        stored: list[StoredPhoto] = []
        video_key: UUID | None = None
        removed: list[UUID] = []
        try:
            async with self.begin():
                post = await self._lock_owned(post_id, author_id)
                next_text = post.text if text is None else _post_text(text)
                has_video = video is not None or (
                    post.video_key is not None and not remove_video
                )
                if order is None:
                    if uploads:
                        raise InvalidPostError("Укажи порядок новых фотографий.")
                    _validate_content(next_text, len(post.photos), has_video)
                else:
                    _validate_content(next_text, len(order), has_video)
                    old = {photo.id: photo for photo in post.photos}
                    _validate_order(order, old.keys(), len(uploads))
                    stored = await asyncio.to_thread(self.storage.save, uploads)
                    photos = []
                    for position, item in enumerate(order, start=1):
                        photo = (
                            old.pop(item)
                            if isinstance(item, UUID)
                            else _new_photo(stored[item], position)
                        )
                        photo.position = position
                        photos.append(photo)
                    post.photos = photos
                    removed = [photo.storage_key for photo in old.values()]
                if video is not None or remove_video:
                    if post.video_key is not None:
                        removed.append(post.video_key)
                    saved = (
                        await asyncio.to_thread(save_video, self.storage, video)
                        if video is not None
                        else None
                    )
                    video_key = saved.key if saved else None
                    _set_video(post, saved)
                post.text = next_text
                if event_date is not None:
                    post.event_date = event_date or None
                post.updated_at = datetime.now(UTC)
        except Exception as exc:
            await self._discard_failed_uploads(stored, video_key, exc)
            raise
        await asyncio.to_thread(self.storage.remove, removed)
        return post

    async def delete(self, post_id: UUID, author_id: UUID) -> None:
        async with self.begin():
            post = await self._lock_owned(post_id, author_id)
            post.deleted_at = datetime.now(UTC)
            post.pinned = False

    async def set_pin(self, post_id: UUID, *, enabled: bool) -> None:
        async with self.begin():
            await self.posts.lock_feed_pin()
            post = await self._lock_visible(post_id)
            if enabled:
                await self.posts.clear_other_pin(post_id)
            post.pinned = enabled

    async def set_heart(self, post_id: UUID, account_id: UUID, enabled: bool) -> None:
        async with self.begin():
            post = await self._lock_visible(post_id)
            if post.author_id == account_id:
                raise OwnPostHeartError
            post.hearted_by = account_id if enabled else None

    async def list_deleted(self, author_id: UUID) -> list[Post]:
        return await self.posts.list_deleted(
            author_id, datetime.now(UTC) - RESTORE_WINDOW
        )

    async def restore(self, post_id: UUID, author_id: UUID) -> Post:
        async with self.begin():
            post = await self.posts.get_for_update(post_id)
            if post is None or post.author_id != author_id:
                raise PostNotFoundError
            if post.deleted_at is None:
                raise PostAlreadyActiveError
            if datetime.now(UTC) >= restore_deadline(post.deleted_at):
                raise PostRestoreExpiredError
            post.deleted_at = None
        return post

    async def purge_expired(self, limit: int = 50) -> int:
        cutoff = datetime.now(UTC) - RESTORE_WINDOW
        deleted = 0
        async with self.begin():
            for post in await self.posts.lock_expired(cutoff, limit):
                keys = [photo.storage_key for photo in post.photos]
                if post.video_key is not None:
                    keys.append(post.video_key)
                # Keep the expired row as a retry record until all files are gone.
                if await asyncio.to_thread(self.storage.remove, keys):
                    await self.posts.remove(post)
                    deleted += 1
        return deleted

    async def photo_zip(self, post_id: UUID, output: BinaryIO) -> int:
        async with self.begin():
            post = await self.get(post_id)
            photos = [
                (
                    self.storage.path(photo.storage_key),
                    photo.content_type,
                    photo.size_bytes,
                )
                for photo in post.photos
            ]
        if not 1 <= len(photos) <= MAX_PHOTOS:
            raise PostNotFoundError
        try:
            return await asyncio.to_thread(write_photo_zip, output, photos)
        except FileNotFoundError:
            raise PostNotFoundError from None

    async def photo(self, post_id: UUID, photo_id: UUID) -> tuple[Path, str]:
        photo = await self.posts.get_visible_photo(post_id, photo_id)
        if photo is None:
            raise PostNotFoundError
        return self.storage.path(photo.storage_key), photo.content_type

    async def video(self, post_id: UUID, video_key: UUID) -> tuple[Path, str]:
        post = await self.get(post_id)
        if post.video_key != video_key or post.video_content_type is None:
            raise PostNotFoundError
        return self.storage.path(video_key), post.video_content_type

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

    async def _discard_failed_uploads(
        self, photos: list[StoredPhoto], video_key: UUID | None, error: Exception
    ) -> None:
        # A dropped connection during COMMIT may mean the commit succeeded.
        if not (isinstance(error, DBAPIError) and error.connection_invalidated):
            keys = [photo.key for photo in photos]
            if video_key is not None:
                keys.append(video_key)
            await asyncio.to_thread(self.storage.remove, keys)


def restore_deadline(deleted_at: datetime) -> datetime:
    return deleted_at.astimezone(UTC) + RESTORE_WINDOW


def _set_video(post: Post, video: StoredVideo | None) -> None:
    post.video_key = video.key if video else None
    post.video_content_type = video.content_type if video else None
    post.video_size_bytes = video.size_bytes if video else None
    post.video_duration_ms = video.duration_ms if video else None


def _new_photo(photo: StoredPhoto, position: int) -> PostPhoto:
    return PostPhoto(
        id=uuid4(),
        storage_key=photo.key,
        position=position,
        content_type=photo.content_type,
        size_bytes=photo.size_bytes,
        sha256=photo.sha256,
    )


def _post_text(text: str | None) -> str | None:
    if text is None or not text.strip():
        return None
    if "\x00" in text:
        raise InvalidPostError("Текст не может содержать нулевой символ.")
    return text


def _validate_content(text: str | None, photo_count: int, has_video: bool) -> None:
    if photo_count > MAX_PHOTOS:
        raise InvalidPostError("Не больше 10 фотографий в посте.")
    if not text and not photo_count and not has_video:
        raise InvalidPostError("Добавь текст, фотографию или видео.")


def _validate_order(
    order: list[UUID | int], existing: Iterable[UUID], upload_count: int
) -> None:
    photo_ids = {item for item in order if isinstance(item, UUID)}
    upload_ids = {item for item in order if isinstance(item, int)}
    if (
        len(set(order)) != len(order)
        or not photo_ids.issubset(existing)
        or upload_ids != set(range(upload_count))
    ):
        raise InvalidPostError("Некорректный порядок фотографий.")
