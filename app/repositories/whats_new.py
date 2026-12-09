from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.post import Post
from app.models.post_comment import PostComment


class WhatsNewRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def posts(self, account_id: UUID, limit: int) -> list[Post]:
        since = (
            select(func.coalesce(Account.posts_seen_at, Account.created_at))
            .where(Account.id == account_id)
            .scalar_subquery()
        )
        return list(
            await self.session.scalars(
                select(Post)
                .where(
                    Post.deleted_at.is_(None),
                    Post.author_id != account_id,
                    Post.created_at > since,
                )
                .order_by(Post.created_at.desc(), Post.id.desc())
                .limit(limit)
            )
        )

    async def comments(self, account_id: UUID, limit: int) -> list[PostComment]:
        return list(
            await self.session.scalars(
                select(PostComment)
                .join(Post, Post.id == PostComment.post_id)
                .where(
                    Post.deleted_at.is_(None),
                    PostComment.author_id != account_id,
                    PostComment.read_by_other.is_(False),
                )
                .order_by(PostComment.created_at.desc(), PostComment.id.desc())
                .limit(limit)
            )
        )

    async def mark_posts_seen(self, account_id: UUID, through_post_id: UUID) -> bool:
        seen_at = await self.session.scalar(
            select(Post.created_at).where(
                Post.id == through_post_id,
                Post.author_id != account_id,
                Post.deleted_at.is_(None),
            )
        )
        if seen_at is None:
            return False
        await self.session.execute(
            update(Account)
            .where(
                Account.id == account_id,
                func.coalesce(Account.posts_seen_at, Account.created_at) < seen_at,
            )
            .values(posts_seen_at=seen_at)
        )
        return True
