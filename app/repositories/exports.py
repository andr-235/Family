from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.album import Album, AlbumPost
from app.models.post import Post
from app.models.post_photo import PostPhoto


class ExportsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def album_exists(self, album_id: UUID) -> bool:
        return await self.session.get(Album, album_id) is not None

    async def album_photos(self, album_id: UUID, limit: int) -> list[PostPhoto]:
        rows = await self.session.scalars(
            select(PostPhoto)
            .join(Post, Post.id == PostPhoto.post_id)
            .join(AlbumPost, AlbumPost.post_id == Post.id)
            .where(AlbumPost.album_id == album_id, Post.deleted_at.is_(None))
            .order_by(Post.created_at.desc(), Post.id.desc(), PostPhoto.position)
            .limit(limit)
        )
        return list(rows)

    async def selected_visible_photos(self, photo_ids: list[UUID]) -> list[PostPhoto]:
        rows = await self.session.scalars(
            select(PostPhoto)
            .join(Post, Post.id == PostPhoto.post_id)
            .where(PostPhoto.id.in_(photo_ids), Post.deleted_at.is_(None))
        )
        return list(rows)

    async def visible_text_bytes(self, limit: int) -> int:
        sizes = (
            select(func.octet_length(Post.text).label("size"))
            .where(Post.deleted_at.is_(None))
            .order_by(Post.created_at, Post.id)
            .limit(limit)
            .subquery()
        )
        return await self.session.scalar(select(func.sum(sizes.c.size))) or 0

    async def visible_posts(self, limit: int) -> list[tuple[Post, Album | None]]:
        rows = await self.session.execute(
            select(Post, Album)
            .outerjoin(AlbumPost, AlbumPost.post_id == Post.id)
            .outerjoin(Album, Album.id == AlbumPost.album_id)
            .where(Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(Post.created_at, Post.id)
            .limit(limit)
        )
        return [(post, album) for post, album in rows.unique()]
