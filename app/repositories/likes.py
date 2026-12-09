from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post
from app.models.post_like import LikeType, PostLike


class LikesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_visible_post_author(self, post_id: UUID) -> UUID | None:
        return await self.session.scalar(
            select(Post.author_id)
            .where(Post.id == post_id, Post.deleted_at.is_(None))
            .with_for_update()
        )

    async def set_post_like(
        self, post_id: UUID, account_id: UUID, type_: LikeType
    ) -> None:
        await self.session.execute(
            insert(PostLike)
            .values(post_id=post_id, account_id=account_id, type=type_)
            .on_conflict_do_update(
                index_elements=[PostLike.post_id, PostLike.account_id],
                set_={"type": type_},
            )
        )

    async def remove_post_like(self, post_id: UUID, account_id: UUID) -> None:
        await self.session.execute(
            delete(PostLike).where(
                PostLike.post_id == post_id, PostLike.account_id == account_id
            )
        )
