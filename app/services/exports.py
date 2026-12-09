from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from typing import BinaryIO
from uuid import UUID

from starlette.concurrency import run_in_threadpool

from app.infrastructure.family_zip import ArchiveEntry, write_family_zip
from app.infrastructure.photo_storage import MAX_PHOTO_BYTES, PhotoStorage
from app.infrastructure.photo_zip import original_extension
from app.models.post_photo import PostPhoto
from app.repositories.exports import ExportsRepository
from app.services.errors import AlbumNotFoundError

MAX_ALBUM_PHOTOS = 250
MAX_SELECTED_PHOTOS = 20
MAX_SELECTION_BYTES = 128 * 1024 * 1024
MAX_EXPORT_POSTS = 2_000
MAX_EXPORT_ATTACHMENTS = 2_000
MAX_ARCHIVE_BYTES = 512 * 1024 * 1024
MAX_EXPORT_TEXT_BYTES = 16 * 1024 * 1024


class ArchiveLimitError(Exception):
    pass


class EmptyAlbumError(Exception):
    pass


class ExportsService:
    def __init__(
        self,
        repo: ExportsRepository,
        storage: PhotoStorage,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.repo = repo
        self.storage = storage
        self.begin = begin

    async def album_zip(self, album_id: UUID, output: BinaryIO) -> int:
        async with self.begin():
            if not await self.repo.album_exists(album_id):
                raise AlbumNotFoundError
            photos = await self.repo.album_photos(album_id, MAX_ALBUM_PHOTOS + 1)
        if not photos:
            raise EmptyAlbumError
        if len(photos) > MAX_ALBUM_PHOTOS:
            raise ArchiveLimitError
        return await self._write(output, self._numbered_photos(photos))

    async def selected_zip(self, photo_ids: list[UUID], output: BinaryIO) -> int:
        async with self.begin():
            photos = await self.repo.selected_visible_photos(photo_ids)
        by_id = {photo.id: photo for photo in photos}
        if any(photo_id not in by_id for photo_id in photo_ids):
            raise FileNotFoundError
        entries = self._numbered_photos([by_id[photo_id] for photo_id in photo_ids])
        if sum(entry.size for entry in entries) > MAX_SELECTION_BYTES:
            raise ArchiveLimitError
        return await self._write(output, entries)

    def _numbered_photos(self, photos: list[PostPhoto]) -> list[ArchiveEntry]:
        return [
            self._photo_entry(photo, f"photo-{index:03d}")
            for index, photo in enumerate(photos, start=1)
        ]

    async def family_zip(self, output: BinaryIO) -> int:
        async with self.begin():
            if (
                await self.repo.visible_text_bytes(MAX_EXPORT_POSTS + 1)
                > MAX_EXPORT_TEXT_BYTES
            ):
                raise ArchiveLimitError
            rows = await self.repo.visible_posts(MAX_EXPORT_POSTS + 1)
        if len(rows) > MAX_EXPORT_POSTS:
            raise ArchiveLimitError

        albums: dict[str, str] = {}
        posts: list[dict[str, object]] = []
        entries: list[ArchiveEntry] = []
        for post, album in rows:
            album_id = str(album.id) if album is not None else None
            if album_id is not None and album is not None:
                albums[album_id] = album.name

            attachments: list[dict[str, object]] = []
            for photo in post.photos:
                entry = self._photo_entry(
                    photo, f"posts/{post.id}/photo-{photo.position:02d}-{photo.id}"
                )
                entries.append(entry)
                attachments.append(
                    {
                        "id": str(photo.id),
                        "type": "photo",
                        "position": photo.position,
                        "content_type": photo.content_type,
                        "size_bytes": photo.size_bytes,
                        "path": entry.name,
                    }
                )
            if post.video_key is not None:
                video_type = post.video_content_type
                video_size = post.video_size_bytes
                extension = {"video/mp4": "mp4", "video/webm": "webm"}.get(
                    video_type or ""
                )
                if extension is None or video_size is None or video_size < 1:
                    raise FileNotFoundError
                path = f"posts/{post.id}/video.{extension}"
                entries.append(
                    ArchiveEntry(path, self.storage.path(post.video_key), video_size)
                )
                attachments.append(
                    {
                        "type": "video",
                        "content_type": video_type,
                        "size_bytes": video_size,
                        "duration_ms": post.video_duration_ms,
                        "path": path,
                    }
                )
            if len(entries) > MAX_EXPORT_ATTACHMENTS:
                raise ArchiveLimitError
            posts.append(
                {
                    "id": str(post.id),
                    "author_id": str(post.author_id),
                    "text": post.text,
                    "event_date": post.event_date.isoformat()
                    if post.event_date
                    else None,
                    "created_at": post.created_at.astimezone(UTC).isoformat(),
                    "updated_at": post.updated_at.astimezone(UTC).isoformat()
                    if post.updated_at is not None
                    else None,
                    "album_id": album_id,
                    "attachments": attachments,
                }
            )

        manifest = {
            "version": 1,
            "exported_at": datetime.now(UTC).isoformat(),
            "albums": [
                {"id": album_id, "name": name} for album_id, name in albums.items()
            ],
            "posts": posts,
        }
        return await self._write(output, entries, manifest)

    def _photo_entry(self, photo: PostPhoto, stem: str) -> ArchiveEntry:
        extension = original_extension(photo.content_type)
        if extension is None or not 1 <= photo.size_bytes <= MAX_PHOTO_BYTES:
            raise FileNotFoundError
        return ArchiveEntry(
            f"{stem}.{extension}",
            self.storage.path(photo.storage_key),
            photo.size_bytes,
        )

    @staticmethod
    async def _write(
        output: BinaryIO,
        entries: list[ArchiveEntry],
        manifest: dict[str, object] | None = None,
    ) -> int:
        if sum(entry.size for entry in entries) > MAX_ARCHIVE_BYTES:
            raise ArchiveLimitError
        return await run_in_threadpool(write_family_zip, output, entries, manifest)
