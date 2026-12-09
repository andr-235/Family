from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, cast, func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.album import Album, AlbumPost
from app.models.post import Post
from app.models.post_comment import PostComment
from app.models.post_photo import PostPhoto


class PostsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, post: Post) -> None:
        self.session.add(post)

    async def list_visible(
        self, limit: int, offset: int, *, pin_first: bool = False
    ) -> list[Post]:
        if offset > 2**63 - 1:
            return []
        order = (Post.created_at.desc(), Post.id.desc())
        if pin_first:
            order = (Post.pinned.desc(), *order)
        rows = await self.session.scalars(
            select(Post)
            .where(Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(*order)
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def list_visible_cursor(
        self,
        limit: int,
        *,
        snapshot: datetime,
        after: tuple[datetime, UUID] | None,
        pinned_id: UUID | None,
        first: bool,
    ) -> list[Post]:
        query = select(Post).where(
            Post.deleted_at.is_(None), Post.created_at <= snapshot
        )
        order = (Post.created_at.desc(), Post.id.desc())
        if first:
            order = (Post.pinned.desc(), *order)
        if pinned_id is not None:
            query = query.where(Post.id != pinned_id)
        if after is not None:
            query = query.where(tuple_(Post.created_at, Post.id) < tuple_(*after))
        rows = await self.session.scalars(
            query.options(selectinload(Post.photos)).order_by(*order).limit(limit)
        )
        return list(rows)

    async def list_archive(
        self, limit: int, offset: int, *, month: str | None = None
    ) -> list[Post]:
        if offset > 2**63 - 1:
            return []
        day = func.coalesce(
            Post.event_date, cast(func.timezone("UTC", Post.created_at), Date)
        )
        query = select(Post).where(Post.deleted_at.is_(None), Post.photos.any())
        if month:
            year, month_number = (int(value) for value in month.split("-"))
            query = query.where(
                func.extract("year", day) == year,
                func.extract("month", day) == month_number,
            )
        rows = await self.session.scalars(
            query.options(selectinload(Post.photos))
            .order_by(day.desc(), Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def save_photo_digests(self, digests: dict[UUID, str]) -> None:
        for photo_id, digest in sorted(digests.items()):
            await self.session.execute(
                update(PostPhoto)
                .where(PostPhoto.id == photo_id, PostPhoto.sha256.is_(None))
                .values(sha256=digest)
                .execution_options(synchronize_session=False)
            )

    async def list_memories(self, day: date, limit: int, offset: int) -> list[Post]:
        if offset > 2**63 - 1:
            return []
        effective_day = func.coalesce(
            Post.event_date, cast(func.timezone("UTC", Post.created_at), Date)
        )
        rows = await self.session.scalars(
            select(Post)
            .where(
                Post.deleted_at.is_(None),
                effective_day < day.replace(month=1, day=1),
                func.extract("month", effective_day) == day.month,
                func.extract("day", effective_day) == day.day,
            )
            .options(selectinload(Post.photos))
            .order_by(effective_day.desc(), Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def lock_feed_pin(self) -> None:
        # Serialize changes to the single shared pin before locking any post.
        await self.session.execute(select(func.pg_advisory_xact_lock(460971, 1)))

    async def clear_other_pin(self, post_id: UUID) -> None:
        await self.session.execute(
            update(Post)
            .where(Post.pinned.is_(True), Post.id != post_id)
            .values(pinned=False)
        )

    async def list_post_albums(self, post_ids: list[UUID]) -> dict[UUID, Album]:
        if not post_ids:
            return {}
        rows = await self.session.execute(
            select(AlbumPost.post_id, Album)
            .join(Album, Album.id == AlbumPost.album_id)
            .where(AlbumPost.post_id.in_(post_ids))
        )
        return {post_id: album for post_id, album in rows}

    async def unread_comments(
        self, post_ids: list[UUID], reader_id: UUID
    ) -> dict[UUID, UUID]:
        if not post_ids:
            return {}
        newest = (
            select(PostComment.id)
            .where(
                PostComment.post_id == Post.id,
                PostComment.author_id != reader_id,
                PostComment.read_by_other.is_(False),
            )
            .order_by(PostComment.created_at.desc(), PostComment.id.desc())
            .limit(1)
            .scalar_subquery()
        )
        rows = await self.session.execute(
            select(Post.id, newest).where(
                Post.id.in_(post_ids), Post.deleted_at.is_(None)
            )
        )
        return {
            post_id: comment_id
            for post_id, comment_id in rows
            if comment_id is not None
        }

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
