from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload, selectinload

from app.models.album import Album, AlbumMembership
from app.models.post import Post


class ExportsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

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
            .outerjoin(AlbumMembership, AlbumMembership.post_id == Post.id)
            .outerjoin(Album, Album.id == AlbumMembership.album_id)
            .where(Post.deleted_at.is_(None))
            .options(selectinload(Post.photos), raiseload(Post.likes))
            .order_by(Post.created_at, Post.id)
            .limit(limit)
        )
        return [(post, album) for post, album in rows.unique()]
