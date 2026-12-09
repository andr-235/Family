from sqlalchemy import false, func, select, true
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post
from app.models.post_photo import PostPhoto


class StorageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def original_bytes(self) -> tuple[int, int, int]:
        media = (
            select(
                PostPhoto.size_bytes.label("size_bytes"),
                Post.deleted_at.label("deleted_at"),
                false().label("video"),
            )
            .join(Post, Post.id == PostPhoto.post_id)
            .union_all(
                select(Post.video_size_bytes, Post.deleted_at, true()).where(
                    Post.video_key.is_not(None)
                )
            )
            .subquery()
        )
        size = func.sum(media.c.size_bytes)
        result = await self.session.execute(
            select(
                func.coalesce(size.filter(media.c.video.is_(False)), 0),
                func.coalesce(size.filter(media.c.video.is_(True)), 0),
                func.coalesce(size.filter(media.c.deleted_at.is_not(None)), 0),
            )
        )
        photos, videos, pending = result.one()
        return photos, videos, pending
