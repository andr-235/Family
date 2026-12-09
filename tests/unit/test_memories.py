from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock
from uuid import uuid4

from app.api.dependencies import get_auth_service, get_posts_service
from app.models.post import Post
from app.services.auth import AuthService
from app.services.posts import PostsService
from main import app
from tests.http_helpers import request


class MemoriesApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.auth = Mock(spec_set=AuthService)
        self.accounts = {
            role: SimpleNamespace(id=uuid4(), role=role) for role in ("owner", "member")
        }
        self.auth.current_account.side_effect = self.accounts.get
        self.service = Mock(spec_set=PostsService)
        self.service.memories.return_value = []
        self.service.unread_comments.return_value = {}
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_posts_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)

    async def test_owner_and_member_see_the_same_memories(self) -> None:
        post = Post(
            id=uuid4(),
            author_id=self.accounts["member"].id,
            created_at=datetime(2026, 8, 24, tzinfo=UTC),
            event_date=date(2024, 2, 29),
            text="29 февраля",
            photos=[],
        )
        self.service.memories.return_value = [post]
        for role, account in self.accounts.items():
            status, headers, body = await request(
                app,
                "GET",
                "/api/v1/memories?day=2028-02-29&limit=1&offset=2",
                bearer=role,
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers[b"cache-control"], b"private, no-store")
            assert isinstance(body, dict)
            self.assertEqual((body["limit"], body["offset"]), (1, 2))
            self.assertEqual(body["items"][0]["id"], str(post.id))
            self.assertEqual(body["items"][0]["event_date"], "2024-02-29")
            self.assertIsNone(body["next_offset"])
            self.assertEqual(body["previous_offset"], 1)
            self.service.memories.assert_awaited_with(date(2028, 2, 29), 2, 2)
            self.service.unread_comments.assert_awaited_with([post], account.id)

    async def test_empty_day_and_rejected_unauthorized_requests(self) -> None:
        url = "/api/v1/memories?day=2028-02-29"
        for bearer in (None, "bad"):
            self.assertEqual((await request(app, "GET", url, bearer=bearer))[0], 401)
        self.service.memories.assert_not_awaited()
        status, _, body = await request(app, "GET", url, bearer="member")
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {
                "items": [],
                "limit": 20,
                "offset": 0,
                "next_offset": None,
                "previous_offset": None,
            },
        )

    async def test_query_requires_valid_calendar_date_and_pagination(self) -> None:
        for query in (
            "",
            "day=2026-02-29",
            "day=2026-2-9",
            "day=0",
            "day=2028-02-29&limit=0",
        ):
            with self.subTest(query=query):
                status, _, _ = await request(
                    app, "GET", f"/api/v1/memories?{query}", bearer="owner"
                )
                self.assertEqual(status, 422)
        self.service.memories.assert_not_awaited()
