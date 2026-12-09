from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Row, func, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.album import Album, AlbumMembership
from app.models.media_cleanup import PendingMediaDeletion
from app.models.post import Post
from app.models.post_favorite import PostFavorite
from app.repositories.comments import latest_unread_comment_id
from app.repositories.post_queries import effective_post_date

_russian_upper = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"


class PostsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, post: Post) -> None:
        self.session.add(post)

    def queue_media_cleanup(
        self, files: dict[UUID, tuple[int, bool]], now: datetime
    ) -> None:
        self.session.add_all(
            PendingMediaDeletion(
                storage_key=key, size_bytes=size, is_video=is_video, attempted_at=now
            )
            for key, (size, is_video) in files.items()
        )

    async def lock_media_cleanup(self, limit: int) -> list[PendingMediaDeletion]:
        rows = await self.session.scalars(
            select(PendingMediaDeletion)
            .order_by(
                PendingMediaDeletion.attempted_at, PendingMediaDeletion.storage_key
            )
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list(rows)

    async def finish_media_cleanup(self, item: PendingMediaDeletion) -> None:
        await self.session.delete(item)

    async def list_visible(
        self, limit: int, offset: int, *, pin_first: bool = False
    ) -> list[Post]:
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

    async def search(
        self,
        *,
        terms: list[str],
        date_from: date | None,
        date_to: date | None,
        album_id: UUID | None,
        limit: int,
        offset: int,
    ) -> list[Row[tuple[UUID, str | None, date | None, datetime]]]:
        day = effective_post_date()
        query = select(Post.id, Post.text, Post.event_date, Post.created_at).where(
            Post.deleted_at.is_(None)
        )
        if terms:
            # Russian case matching must also work in databases using the C locale.
            text = func.lower(
                func.translate(Post.text, _russian_upper, _russian_upper.lower())
            )
            query = query.where(
                *(text.contains(term.lower(), autoescape=True) for term in terms)
            )
        if date_from is not None:
            query = query.where(day >= date_from)
        if date_to is not None:
            query = query.where(day <= date_to)
        if album_id is not None:
            query = query.where(
                select(AlbumMembership.post_id)
                .where(
                    AlbumMembership.album_id == album_id,
                    AlbumMembership.post_id == Post.id,
                )
                .exists()
            )
        rows = await self.session.execute(
            query.order_by(day.desc(), Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def list_memories(self, day: date, limit: int, offset: int) -> list[Post]:
        effective_day = effective_post_date()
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
            select(AlbumMembership.post_id, Album)
            .join(Album, Album.id == AlbumMembership.album_id)
            .where(AlbumMembership.post_id.in_(post_ids))
        )
        return {post_id: album for post_id, album in rows}

    async def favorite_ids(self, post_ids: list[UUID], reader_id: UUID) -> set[UUID]:
        if not post_ids:
            return set()
        rows = await self.session.scalars(
            select(PostFavorite.post_id).where(
                PostFavorite.account_id == reader_id,
                PostFavorite.post_id.in_(post_ids),
            )
        )
        return set(rows)

    async def unread_comments(
        self, post_ids: list[UUID], reader_id: UUID
    ) -> dict[UUID, UUID]:
        if not post_ids:
            return {}
        rows = await self.session.execute(
            select(Post.id, latest_unread_comment_id(reader_id)).where(
                Post.id.in_(post_ids), Post.deleted_at.is_(None)
            )
        )
        return {
            post_id: comment_id
            for post_id, comment_id in rows
            if comment_id is not None
        }

    async def lock_pending_deletions(self, limit: int) -> list[Post]:
        rows = await self.session.scalars(
            select(Post)
            .where(Post.deleted_at.is_not(None))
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
