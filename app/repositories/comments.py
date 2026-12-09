from uuid import UUID

from sqlalchemy import select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.post import Post
from app.models.post_comment import PostComment


class CommentsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_visible_post(self, post_id: UUID) -> bool:
        found = await self.session.scalar(
            select(Post.id)
            .where(Post.id == post_id, Post.deleted_at.is_(None))
            .with_for_update()
        )
        return found is not None

    async def list(self, post_id: UUID) -> list[PostComment]:
        rows = await self.session.scalars(
            select(PostComment)
            .where(PostComment.post_id == post_id)
            .order_by(PostComment.created_at, PostComment.id)
        )
        return list(rows)

    async def get(self, post_id: UUID, comment_id: UUID) -> PostComment | None:
        return await self.session.scalar(
            select(PostComment).where(
                PostComment.post_id == post_id, PostComment.id == comment_id
            )
        )

    async def mark_read(self, through: PostComment, reader_id: UUID) -> None:
        await self.session.execute(
            update(PostComment)
            .where(
                PostComment.post_id == through.post_id,
                PostComment.author_id != reader_id,
                PostComment.read_by_other.is_(False),
                tuple_(PostComment.created_at, PostComment.id)
                <= tuple_(through.created_at, through.id),
            )
            .values(read_by_other=True)
            .execution_options(synchronize_session=False)
        )

    def add(self, comment: PostComment) -> None:
        self.session.add(comment)

    async def remove(self, comment: PostComment) -> None:
        await self.session.delete(comment)
