from datetime import UTC, date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlencode
from uuid import uuid4

from fastapi import FastAPI
from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_auth_service
from app.api.search import get_search_service, router
from app.repositories.search import SearchRepository
from app.services.search import SearchService
from tests.http_helpers import request

PATH = "/api/v1/search/posts"


class SearchApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.app = FastAPI()
        self.app.include_router(router)
        self.repo = Mock(spec_set=SearchRepository)
        auth = AsyncMock()
        auth.current_account.side_effect = {
            "owner": SimpleNamespace(id=uuid4(), role="owner"),
            "member": SimpleNamespace(id=uuid4(), role="member"),
        }.get
        self.app.dependency_overrides[get_auth_service] = lambda: auth
        self.app.dependency_overrides[get_search_service] = lambda: SearchService(
            self.repo
        )

    async def test_signed_members_filter_and_receive_bounded_private_page(self) -> None:
        post_id, album_id = uuid4(), uuid4()
        created_at = datetime(2026, 1, 2, 1, tzinfo=timezone(timedelta(hours=3)))
        self.repo.find.return_value = [
            (post_id, "Море 10%", None, created_at),
            (uuid4(), "Другой пост", None, created_at),
        ]
        query = urlencode(
            {
                "q": "  МОРЕ  10%  ",
                "album_id": str(album_id),
                "date_from": "2025-01-01",
                "date_to": "2026-01-01",
                "limit": 1,
                "offset": 2,
            }
        )
        for bearer in ("owner", "member"):
            status, headers, body = await request(
                self.app, "GET", f"{PATH}?{query}", bearer=bearer
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers[b"cache-control"], b"private, no-store")
            assert isinstance(body, dict)
            self.assertEqual(body["has_more"], True)
            self.assertEqual((body["limit"], body["offset"]), (1, 2))
            self.assertEqual((body["next_offset"], body["previous_offset"]), (3, 1))
            self.assertEqual(len(body["items"]), 1)
            item = body["items"][0]
            self.assertEqual(set(item), {"id", "text", "event_date", "created_at"})
            self.assertEqual(item["id"], str(post_id))
            self.assertEqual(item["text"], "Море 10%")
            self.assertEqual(
                datetime.fromisoformat(item["created_at"]), created_at.astimezone(UTC)
            )
        self.repo.find.assert_awaited_with(
            terms=["МОРЕ", "10%"],
            date_from=date(2025, 1, 1),
            date_to=date(2026, 1, 1),
            album_id=album_id,
            limit=2,
            offset=2,
        )

    async def test_does_not_query_without_session_or_with_invalid_filters(self) -> None:
        self.assertEqual((await request(self.app, "GET", f"{PATH}?q=sea"))[0], 401)
        self.assertEqual(
            (await request(self.app, "GET", f"{PATH}?q=sea", bearer="bad"))[0], 401
        )
        for params in (
            {},
            {"q": "  "},
            {"q": "winter\x00"},
            {"q": "x" * 121},
            {"q": " ".join(["term"] * 9)},
            {"q": "winter", "limit": 51},
            {"q": "winter", "offset": 100001},
            {"q": "winter", "unexpected": "field"},
            {"date_from": "0"},
            {"date_from": "2026-W01-1"},
            {"date_from": "2026-02-31"},
            {"date_from": "2026-12-01", "date_to": "2025-01-01"},
            {"album_id": "no"},
        ):
            with self.subTest(params=params):
                self.assertEqual(
                    (
                        await request(
                            self.app,
                            "GET",
                            f"{PATH}?{urlencode(params)}",
                            bearer="member",
                        )
                    )[0],
                    422,
                )
        self.repo.find.assert_not_awaited()

    async def test_filter_only_and_last_page_are_supported(self) -> None:
        self.repo.find.return_value = []
        status, _, body = await request(
            self.app, "GET", f"{PATH}?date_from=2026-01-01", bearer="member"
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {
                "items": [],
                "limit": 20,
                "offset": 0,
                "has_more": False,
                "next_offset": None,
                "previous_offset": None,
            },
        )


class SearchSqlTest(IsolatedAsyncioTestCase):
    async def test_query_uses_literal_bound_patterns_and_excludes_deleted(self) -> None:
        session = Mock(spec_set=AsyncSession)
        session.execute.return_value = []
        album_id = uuid4()
        await SearchRepository(session).find(
            terms=["ЁЛКА", "x%_/'"],
            date_from=date(2026, 1, 1),
            date_to=date(2026, 1, 31),
            album_id=album_id,
            limit=21,
            offset=40,
        )
        assert session.execute.await_args is not None
        stmt = session.execute.await_args.args[0]
        sql = stmt.compile(dialect=postgresql.dialect())
        query = str(sql)
        self.assertIn("posts.deleted_at IS NULL", query)
        self.assertIn("LEFT(", query.upper())
        self.assertIn("coalesce(posts.event_date, CAST(timezone(", query)
        self.assertIn("album_posts.post_id = posts.id", query)
        self.assertIn("ESCAPE '/'", query)
        self.assertNotIn("ЁЛКА", query)
        self.assertNotIn("x%_/'", query)
        self.assertIn("ёлка", sql.params.values())
        self.assertIn("x/%/_//'", sql.params.values())
        self.assertIn(album_id, sql.params.values())
        self.assertIn(400, sql.params.values())
