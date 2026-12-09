from uuid import UUID

from sqlalchemy import select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.selectable import ScalarSelect

from app.models.post import Post
from app.models.post_comment import PostComment

POST_DETAIL_COMMENT_LIMIT = 100


def latest_unread_comment_id(reader_id: UUID) -> ScalarSelect[UUID]:
    return (
        select(PostComment.id)
        .where(
            PostComment.post_id == Post.id,
            PostComment.author_id != reader_id,
            PostComment.read_by_other.is_(False),
        )
        .order_by(PostComment.created_at.desc(), PostComment.id.desc())
        .limit(1)
        .correlate(Post)
        .scalar_subquery()
    )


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

    async def list_visible(
        self, post_id: UUID, limit: int, offset: int
    ) -> list[PostComment] | None:
        page = aliased(
            PostComment,
            select(PostComment)
            .where(PostComment.post_id == post_id)
            .order_by(PostComment.created_at, PostComment.id)
            .limit(limit)
            .offset(offset)
            .subquery(),
        )
        # One snapshot: an empty page still has a visible post row; a missing
        # or deleted post has no row, even if its comments are still stored.
        rows = (
            await self.session.scalars(
                select(page)
                .select_from(Post)
                .outerjoin(page, page.post_id == Post.id)
                .where(Post.id == post_id, Post.deleted_at.is_(None))
                .order_by(page.created_at, page.id)
            )
        ).all()
        return [comment for comment in rows if comment is not None] if rows else None

    async def list_ids(self, post_id: UUID) -> list[UUID]:
        rows = await self.session.scalars(
            select(PostComment.id)
            .where(PostComment.post_id == post_id)
            .order_by(PostComment.created_at, PostComment.id)
            .limit(POST_DETAIL_COMMENT_LIMIT)
        )
        return list(rows)

    async def get_post_id(self, comment_id: UUID) -> UUID | None:
        return await self.session.scalar(
            select(PostComment.post_id).where(PostComment.id == comment_id)
        )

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
