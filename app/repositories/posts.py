from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.post import Post
from app.models.post_photo import PostPhoto


class PostsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, post: Post) -> None:
        self.session.add(post)

    async def list_visible(self, limit: int, offset: int) -> list[Post]:
        if offset > 2**63 - 1:
            return []
        rows = await self.session.scalars(
            select(Post)
            .where(Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def get_visible(self, post_id: UUID, *, lock: bool = False) -> Post | None:
        query = (
            select(Post)
            .where(Post.id == post_id, Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
        )
        if lock:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def get_visible_photo(
        self, post_id: UUID, photo_id: UUID
    ) -> PostPhoto | None:
        return await self.session.scalar(
            select(PostPhoto)
            .join(Post, Post.id == PostPhoto.post_id)
            .where(
                PostPhoto.id == photo_id,
                PostPhoto.post_id == post_id,
                Post.deleted_at.is_(None),
            )
        )
