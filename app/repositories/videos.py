from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.chat import ChatAttachment, ChatMessage
from app.models.post import Post
from app.models.video_upload import VideoUpload
from app.repositories.media_cleanup import queue_media_cleanup


class VideosRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_owner(self, owner_id: UUID) -> None:
        await self.session.scalar(
            select(Account.id).where(Account.id == owner_id).with_for_update()
        )

    async def active_count(self, owner_id: UUID, now: datetime) -> int:
        return (
            await self.session.scalar(
                select(func.count())
                .select_from(VideoUpload)
                .where(VideoUpload.owner_id == owner_id, VideoUpload.expires_at > now)
            )
            or 0
        )

    def add(self, video: VideoUpload) -> None:
        self.session.add(video)

    async def find(
        self, owner_id: UUID, video_id: UUID, now: datetime, *, lock: bool = False
    ) -> VideoUpload | None:
        query = select(VideoUpload).where(
            VideoUpload.owner_id == owner_id,
            VideoUpload.id == video_id,
            VideoUpload.expires_at > now,
        )
        return await self.session.scalar(query.with_for_update() if lock else query)

    async def cancel_upload(
        self, owner_id: UUID, video_id: UUID, now: datetime
    ) -> None:
        video = await self.find(owner_id, video_id, now, lock=True)
        if video is not None:
            queue_media_cleanup(self.session, {video.id: (video.size_bytes, True)}, now)
            await self.remove(video)

    async def expired(self, now: datetime) -> list[VideoUpload]:
        return list(
            await self.session.scalars(
                select(VideoUpload)
                .where(VideoUpload.expires_at <= now)
                .order_by(VideoUpload.expires_at, VideoUpload.id)
                .limit(100)
                .with_for_update(skip_locked=True)
            )
        )

    async def remove(self, video: VideoUpload) -> None:
        await self.session.delete(video)

    async def get_visible_type(self, video_id: UUID) -> str | None:
        post_type = await self.session.scalar(
            select(Post.video_content_type).where(
                Post.video_key == video_id, Post.deleted_at.is_(None)
            )
        )
        if post_type is not None:
            return post_type
        return await self.session.scalar(
            select(ChatAttachment.content_type)
            .join(ChatMessage, ChatMessage.id == ChatAttachment.message_id)
            .where(
                ChatAttachment.type == "video",
                ChatAttachment.id == video_id,
                ChatMessage.deleted_at.is_(None),
            )
        )
