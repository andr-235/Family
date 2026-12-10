import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from sqlalchemy.exc import DBAPIError

from app.infrastructure.media_storage import MediaStorage
from app.infrastructure.video_storage import save_video
from app.models.post import Post
from app.models.video_upload import VideoUpload
from app.repositories.videos import VideosRepository

UPLOAD_TTL = timedelta(hours=24)
MAX_PENDING_UPLOADS = 5


class VideoNotFoundError(Exception):
    def __init__(self, unavailable_id: UUID | None = None) -> None:
        super().__init__()
        self.unavailable_id = unavailable_id


class VideoUploadLimitError(Exception):
    pass


class VideosService:
    def __init__(
        self,
        repo: VideosRepository,
        storage: MediaStorage,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.repo = repo
        self.storage = storage
        self.begin = begin

    async def upload(self, owner_id: UUID, file: BinaryIO) -> VideoUpload:
        stored = await asyncio.to_thread(save_video, self.storage, file)
        try:
            async with self.begin():
                await self.repo.lock_owner(owner_id)
                now = datetime.now(UTC)
                if await self.repo.active_count(owner_id, now) >= MAX_PENDING_UPLOADS:
                    raise VideoUploadLimitError
                video = VideoUpload(
                    id=stored.key,
                    owner_id=owner_id,
                    content_type=stored.content_type,
                    size_bytes=stored.size_bytes,
                    duration_ms=stored.duration_ms,
                    expires_at=now + UPLOAD_TTL,
                )
                self.repo.add(video)
        except Exception as exc:
            if not (isinstance(exc, DBAPIError) and exc.connection_invalidated):
                await self.remove_file(stored.key)
            raise
        return video

    async def update_attachment(
        self, post: Post, owner_id: UUID, video_id: UUID | None
    ) -> UUID | None:
        # The post and the one-time upload are changed in the same transaction.
        video = (
            await self.claim_upload(owner_id, video_id)
            if video_id is not None
            else None
        )
        previous = post.video_key
        post.video_key = video.id if video else None
        post.video_content_type = video.content_type if video else None
        post.video_size_bytes = video.size_bytes if video else None
        post.video_duration_ms = video.duration_ms if video else None
        return previous

    async def cancel_upload(self, owner_id: UUID, video_id: UUID) -> None:
        async with self.begin():
            await self.repo.cancel_upload(owner_id, video_id, datetime.now(UTC))

    async def claim_upload(self, owner_id: UUID, video_id: UUID) -> VideoUpload:
        video = await self.repo.find(owner_id, video_id, datetime.now(UTC), lock=True)
        if video is None or video.expires_at <= datetime.now(UTC):
            raise VideoNotFoundError(video_id)
        await self.repo.remove(video)
        return video

    async def original(self, owner_id: UUID, video_id: UUID) -> tuple[Path, str]:
        async with self.begin():
            content_type = await self.repo.get_visible_type(video_id)
            if content_type is None:
                video = await self.repo.find(owner_id, video_id, datetime.now(UTC))
                if video is None:
                    raise VideoNotFoundError
                content_type = video.content_type
        return self.storage.path(video_id), content_type

    async def remove_file(self, key: UUID | None) -> bool:
        return key is None or await asyncio.to_thread(self.storage.remove, [key])

    async def purge_expired(self) -> None:
        async with self.begin():
            for video in await self.repo.expired(datetime.now(UTC)):
                if await self.remove_file(video.id):
                    await self.repo.remove(video)
