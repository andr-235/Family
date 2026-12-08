from datetime import datetime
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

    async def list_deleted(self, author_id: UUID, cutoff: datetime) -> list[Post]:
        rows = await self.session.scalars(
            select(Post)
            .where(Post.author_id == author_id, Post.deleted_at > cutoff)
            .options(selectinload(Post.photos))
            .order_by(Post.deleted_at.desc(), Post.id.desc())
        )
        return list(rows)

    async def lock_expired(self, cutoff: datetime, limit: int) -> list[Post]:
        rows = await self.session.scalars(
            select(Post)
            .where(Post.deleted_at <= cutoff)
            .options(selectinload(Post.photos))
            .order_by(Post.deleted_at, Post.id)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(rows)

    async def remove(self, post: Post) -> None:
        await self.session.delete(post)

    async def get_visible(self, post_id: UUID) -> Post | None:
        return await self.session.scalar(
            select(Post)
            .where(Post.id == post_id, Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
        )

    async def get_for_update(self, post_id: UUID) -> Post | None:
        return await self.session.scalar(
            select(Post)
            .where(Post.id == post_id)
            .options(selectinload(Post.photos))
            .with_for_update()
        )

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
