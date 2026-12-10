import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

from sqlalchemy.exc import DBAPIError
from starlette.concurrency import run_in_threadpool

from app.core.post_limits import MAX_PHOTOS
from app.core.utils.pagination import slice_offset_page
from app.infrastructure.media_storage import MediaStorage
from app.infrastructure.photos.archive import write_photo_zip
from app.infrastructure.photos.storage import (
    StoredPhoto,
    photo_fingerprints,
    save_photo,
)
from app.models.photo_upload import PhotoUpload
from app.models.post_photo import PostPhoto
from app.repositories.photos import PhotosRepository
from app.services.errors import (
    AlbumNotFoundError,
    ArchiveLimitError,
    EmptyAlbumError,
    InvalidPostError,
    PostNotFoundError,
)
from app.services.post_views import PostsPage

MAX_ALBUM_PHOTOS = 250
MAX_ALBUM_ZIP_BYTES = 512 * 1024 * 1024
MAX_SELECTION_BYTES = 128 * 1024 * 1024
UPLOAD_TTL = timedelta(hours=24)
MAX_PENDING_UPLOADS = 30


class PhotoUploadNotFoundError(Exception):
    def __init__(self, unavailable_ids: tuple[UUID, ...] = ()) -> None:
        super().__init__()
        self.unavailable_ids = unavailable_ids


class PhotoUploadLimitError(Exception):
    pass


class PhotosService:
    def __init__(
        self,
        repo: PhotosRepository,
        storage: MediaStorage,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.repo = repo
        self.storage = storage
        self.begin = begin

    async def archive_page(
        self, reader_id: UUID, limit: int, offset: int, *, month: str | None = None
    ) -> PostsPage:
        if month and month.startswith("0000-"):
            raise InvalidPostError("Некорректный год фотоархива.")
        async with self.begin():
            rows = await self.repo.list_archive(
                reader_id, limit + 1, offset, month=month
            )
            page, next_offset = slice_offset_page(rows, limit, offset)
            posts = [post for post, _ in page]
            favorite_ids = {post.id for post, saved in page if saved}
            missing = {
                photo.id: photo.storage_key
                for post in posts
                for photo in post.photos
                if photo.sha256 is None
            }

        digests = (
            await asyncio.to_thread(photo_fingerprints, self.storage, missing)
            if missing
            else {}
        )
        if digests:
            async with self.begin():
                await self.repo.save_photo_digests(digests)

        return PostsPage.from_posts(
            posts,
            limit=limit,
            offset=offset,
            next_offset=next_offset,
            digests=digests,
            favorite_ids=favorite_ids,
        )

    async def upload(self, owner_id: UUID, file: BinaryIO) -> PhotoUpload:
        stored = await asyncio.to_thread(save_photo, self.storage, file)
        try:
            async with self.begin():
                await self.repo.lock_owner(owner_id)
                now = datetime.now(UTC)
                if await self.repo.active_count(owner_id, now) >= MAX_PENDING_UPLOADS:
                    raise PhotoUploadLimitError
                photo = PhotoUpload(
                    id=uuid4(),
                    owner_id=owner_id,
                    storage_key=stored.key,
                    content_type=stored.content_type,
                    size_bytes=stored.size_bytes,
                    sha256=stored.sha256,
                    expires_at=now + UPLOAD_TTL,
                )
                self.repo.add(photo)
        except Exception as exc:
            if not (isinstance(exc, DBAPIError) and exc.connection_invalidated):
                await asyncio.to_thread(self.storage.remove, [stored.key])
            raise
        return photo

    async def cancel_upload(self, owner_id: UUID, photo_id: UUID) -> None:
        async with self.begin():
            await self.repo.cancel_upload(owner_id, photo_id, datetime.now(UTC))

    async def _uploaded_original(
        self, owner_id: UUID, photo_id: UUID
    ) -> tuple[Path, str]:
        photos = await self.repo.find(owner_id, [photo_id], datetime.now(UTC))
        if not photos:
            raise PhotoUploadNotFoundError
        photo = photos[0]
        return self.storage.path(photo.storage_key), photo.content_type

    async def claim_uploads(
        self, owner_id: UUID, ids: list[UUID]
    ) -> dict[UUID, StoredPhoto]:
        # Runs in the owning feature's transaction, together with the attachment.
        rows = await self.repo.find(owner_id, ids, datetime.now(UTC), lock=True)
        now = datetime.now(UTC)
        available = {row.id for row in rows if row.expires_at > now}
        unavailable = tuple(photo_id for photo_id in ids if photo_id not in available)
        if unavailable:
            raise PhotoUploadNotFoundError(unavailable)
        for row in rows:
            await self.repo.remove(row)
        return {
            row.id: StoredPhoto(
                row.storage_key, row.content_type, row.size_bytes, row.sha256
            )
            for row in rows
        }

    async def replace_attachments(
        self, owner_id: UUID, ids: list[UUID], existing: list[PostPhoto]
    ) -> tuple[list[PostPhoto], list[PostPhoto]]:
        if len(set(ids)) != len(ids):
            raise InvalidPostError(
                "Фотографии не должны повторяться."  # pragma: no mutate
            )
        old = {photo.id: photo for photo in existing}
        pending = [photo_id for photo_id in ids if photo_id not in old]
        files = await self.claim_uploads(owner_id, pending) if pending else {}
        new: list[PostPhoto] = []
        for position, photo_id in enumerate(ids, start=1):
            photo = old.pop(photo_id, None)
            if photo is None:
                file = files[photo_id]
                photo = PostPhoto(
                    id=photo_id,
                    storage_key=file.key,
                    content_type=file.content_type,
                    size_bytes=file.size_bytes,
                    sha256=file.sha256,
                )
            photo.position = position
            new.append(photo)
        return new, list(old.values())

    async def remove_post_files(self, photos: list[PostPhoto]) -> bool:
        return await asyncio.to_thread(
            self.storage.remove, [photo.storage_key for photo in photos]
        )

    async def original(self, owner_id: UUID, photo_id: UUID) -> tuple[Path, str]:
        async with self.begin():
            photo = await self.repo.get_visible(photo_id)
            if photo is not None:
                return self.storage.path(photo.storage_key), photo.content_type
            return await self._uploaded_original(owner_id, photo_id)

    async def zip(
        self,
        output: BinaryIO,
        *,
        post_id: UUID | None = None,
        album_id: UUID | None = None,
        photo_ids: list[UUID] | None = None,
    ) -> int:
        async with self.begin():
            if post_id is not None:
                rows = await self.repo.list_visible_for_post(post_id)
                if not 1 <= len(rows) <= MAX_PHOTOS:
                    raise PostNotFoundError
                byte_limit = None
            elif album_id is not None:
                if not await self.repo.album_exists(album_id):
                    raise AlbumNotFoundError
                rows = await self.repo.album_photos(album_id, MAX_ALBUM_PHOTOS + 1)
                if not rows:
                    raise EmptyAlbumError
                if len(rows) > MAX_ALBUM_PHOTOS:
                    raise ArchiveLimitError
                byte_limit = MAX_ALBUM_ZIP_BYTES
            elif photo_ids:
                selected = await self.repo.selected_visible_photos(photo_ids)
                by_id = {photo.id: photo for photo in selected}
                if any(photo_id not in by_id for photo_id in photo_ids):
                    raise FileNotFoundError
                rows = [by_id[photo_id] for photo_id in photo_ids]
                byte_limit = MAX_SELECTION_BYTES
            else:
                raise ValueError(
                    "Photo ZIP source is required"  # pragma: no mutate
                )
            photos = [
                (
                    self.storage.path(photo.storage_key),
                    photo.content_type,
                    photo.size_bytes,
                )
                for photo in rows
            ]

        if byte_limit is not None and sum(size for _, _, size in photos) > byte_limit:
            raise ArchiveLimitError
        return await run_in_threadpool(
            write_photo_zip, output, photos, digits=2 if post_id is not None else 3
        )

    async def purge_expired(self) -> None:
        async with self.begin():
            for photo in await self.repo.expired(datetime.now(UTC)):
                if await asyncio.to_thread(self.storage.remove, [photo.storage_key]):
                    await self.repo.remove(photo)
