from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.post import Post
from app.models.post_favorite import PostFavorite


class FavoritesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_posts(self, account_id: UUID, limit: int, offset: int) -> list[Post]:
        if offset > 2**63 - 1:
            return []
        rows = await self.session.scalars(
            select(Post)
            .join(PostFavorite, PostFavorite.post_id == Post.id)
            .where(PostFavorite.account_id == account_id, Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(PostFavorite.saved_at.desc(), PostFavorite.post_id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def saved_ids(self, account_id: UUID, post_ids: list[UUID]) -> list[UUID]:
        rows = await self.session.scalars(
            select(PostFavorite.post_id)
            .join(Post, Post.id == PostFavorite.post_id)
            .where(
                PostFavorite.account_id == account_id,
                PostFavorite.post_id.in_(post_ids),
                Post.deleted_at.is_(None),
            )
        )
        return list(rows)

    async def lock_visible_post(self, post_id: UUID) -> bool:
        post = await self.session.scalar(
            select(Post.id)
            .where(Post.id == post_id, Post.deleted_at.is_(None))
            .with_for_update()
        )
        return post is not None

    async def save(self, account_id: UUID, post_id: UUID) -> None:
        await self.session.execute(
            insert(PostFavorite)
            .values(account_id=account_id, post_id=post_id)
            .on_conflict_do_nothing(index_elements=["account_id", "post_id"])
        )

    async def remove(self, account_id: UUID, post_id: UUID) -> None:
        await self.session.execute(
            delete(PostFavorite).where(
                PostFavorite.account_id == account_id, PostFavorite.post_id == post_id
            )
        )
