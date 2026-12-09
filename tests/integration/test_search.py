import os
from datetime import UTC, date, datetime, timedelta, timezone
from unittest import IsolatedAsyncioTestCase, skipUnless
from unittest.mock import Mock
from uuid import UUID, uuid4

from sqlalchemy import insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import open_db_engine
from app.models.account import Account
from app.models.album import Album, AlbumMembership
from app.models.post import Post
from app.repositories.posts import PostsRepository
from app.services.posts import PostsService


@skipUnless(
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("POSTGRES_DB") == "family_ci",
    "Requires disposable GitHub Actions PostgreSQL",
)
class SearchIntegrationTest(IsolatedAsyncioTestCase):
    async def test_cyrillic_literals_dates_album_visibility_and_pages(self) -> None:
        async with open_db_engine() as engine, engine.connect() as connection:
            transaction = await connection.begin()
            try:
                async with AsyncSession(
                    connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                ) as session:
                    await self._exercise(session)
            finally:
                await transaction.rollback()

    async def _exercise(self, session: AsyncSession) -> None:
        await session.execute(
            pg_insert(Account)
            .values(login="search-ci-owner", role="owner", password_hash="unused")
            .on_conflict_do_nothing()
        )
        author = await session.scalar(select(Account.id).where(Account.role == "owner"))
        assert author is not None
        album = uuid4()
        await session.execute(insert(Album).values(id=album, name="Search"))
        await session.execute(text("SET LOCAL TIME ZONE 'Asia/Tokyo'"))
        equal_time = datetime(2026, 1, 2, 8, tzinfo=timezone(timedelta(hours=9)))
        older, boundary, hidden, wildcard, outside_album, short_match = (
            UUID(int=1),
            UUID(int=5),
            uuid4(),
            uuid4(),
            uuid4(),
            UUID(int=4),
        )
        await session.execute(
            insert(Post),
            [
                {
                    "id": older,
                    "author_id": author,
                    "created_at": equal_time,
                    "event_date": date(2025, 12, 31),
                    "text": "Ёлка была в городе 10%_",
                },
                {
                    "id": boundary,
                    "author_id": author,
                    "created_at": equal_time,
                    "text": "А" * 450 + " ЁЛКА 10%_ В ГОРОДЕ",
                },
                {
                    "id": short_match,
                    "author_id": author,
                    "created_at": equal_time,
                    "text": "Ёлка 10%_ в городе",
                },
                {
                    "id": hidden,
                    "author_id": author,
                    "created_at": equal_time,
                    "deleted_at": equal_time,
                    "text": "ЁЛКА 10%_ В ГОРОДЕ",
                },
                {
                    "id": wildcard,
                    "author_id": author,
                    "created_at": equal_time,
                    "text": "Ёлка 100X в городе",
                },
                {
                    "id": outside_album,
                    "author_id": author,
                    "created_at": equal_time,
                    "text": "ЁЛКА 10%_ В ГОРОДЕ",
                },
            ],
        )
        await session.execute(
            insert(AlbumMembership),
            [
                {"album_id": album, "post_id": post}
                for post in (older, boundary, hidden, wildcard, short_match)
            ],
        )

        search = PostsService(
            PostsRepository(session), session.begin, Mock(), Mock(), Mock(), Mock()
        )
        filters = {
            "q": "городе 10%_ ёлка",
            "album_id": album,
            "limit": 1,
            "date_from": None,
            "date_to": None,
        }
        first = await search.search(offset=0, **filters)
        self.assertEqual([item.id for item in first.items], [boundary])
        excerpt = first.items[0].text
        assert excerpt is not None
        self.assertIn("ЁЛКА 10%_", excerpt)
        self.assertTrue(excerpt.startswith("…"))
        self.assertLessEqual(len(excerpt), 150)
        self.assertTrue(first.has_more)
        second = await search.search(offset=1, **filters)
        self.assertEqual([item.id for item in second.items], [short_match])
        self.assertTrue(second.has_more)
        third = await search.search(offset=2, **filters)
        self.assertEqual([item.id for item in third.items], [older])
        self.assertFalse(third.has_more)
        day = await search.search(
            q="ЁЛКА 10%_",
            date_from=date(2026, 1, 1),
            date_to=date(2026, 1, 1),
            album_id=album,
            limit=20,
            offset=0,
        )
        self.assertEqual([item.id for item in day.items], [boundary, short_match])
        self.assertEqual(day.items[0].created_at.tzinfo, UTC)
