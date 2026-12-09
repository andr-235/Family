from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Date, Row, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.album import AlbumPost
from app.models.post import Post

_russian_upper = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"


class SearchRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def find(
        self,
        *,
        terms: list[str],
        date_from: date | None,
        date_to: date | None,
        album_id: UUID | None,
        limit: int,
        offset: int,
    ) -> list[Row[tuple[UUID, str | None, date | None, datetime]]]:
        day = func.coalesce(
            Post.event_date, cast(func.timezone("UTC", Post.created_at), Date)
        )
        query = select(
            Post.id, func.left(Post.text, 400), Post.event_date, Post.created_at
        ).where(Post.deleted_at.is_(None))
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
                select(AlbumPost.post_id)
                .where(AlbumPost.album_id == album_id, AlbumPost.post_id == Post.id)
                .exists()
            )
        rows = await self.session.execute(
            query.order_by(day.desc(), Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)
