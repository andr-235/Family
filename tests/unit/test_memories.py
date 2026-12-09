from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock
from uuid import uuid4

from app.infrastructure.http.dependencies import get_auth_service, get_posts_service
from app.models.post import Post
from app.repositories.posts import PostsRepository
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
        self.repo = Mock(spec_set=PostsRepository)
        self.repo.list_memories.return_value = []
        self.repo.unread_comments.return_value = {}
        self.repo.favorite_ids.return_value = set()
        service = PostsService(self.repo, Mock(), Mock(), Mock(), Mock(), Mock())
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_posts_service] = lambda: service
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
        self.repo.list_memories.return_value = [post]
        for role, account in self.accounts.items():
            status, headers, body = await request(
                app,
                "GET",
                "/api/v1/posts?day=2028-02-29&limit=1&offset=2",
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
            self.repo.list_memories.assert_awaited_with(date(2028, 2, 29), 2, 2)
            self.repo.unread_comments.assert_awaited_with([post.id], account.id)

    async def test_empty_day_and_rejected_unauthorized_requests(self) -> None:
        url = "/api/v1/posts?day=2028-02-29"
        for bearer in (None, "bad"):
            self.assertEqual((await request(app, "GET", url, bearer=bearer))[0], 401)
        self.repo.list_memories.assert_not_awaited()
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
            "day=",
            "day=2026-02-29",
            "day=2026-2-9",
            "day=0",
            "day=2028-02-29&limit=0",
            "day=2028-02-29&pagination=cursor",
            "day=2028-02-29&pin_first=true",
        ):
            with self.subTest(query=query):
                status, _, _ = await request(
                    app, "GET", f"/api/v1/posts?{query}", bearer="owner"
                )
                self.assertEqual(status, 422)
        self.repo.list_memories.assert_not_awaited()

    async def test_old_route_is_removed_and_offset_uses_only_visible_page(self) -> None:
        self.assertNotIn("/api/v1/memories", app.openapi()["paths"])
        reader_id = self.accounts["owner"].id
        first, next_post = [
            Post(
                id=uuid4(),
                author_id=reader_id,
                created_at=datetime.now(UTC),
                text="memory",
                photos=[],
            )
            for _ in range(2)
        ]
        self.repo.list_memories.return_value = [first, next_post]
        self.repo.favorite_ids.return_value = {first.id}
        status, _, page = await request(
            app, "GET", "/api/v1/posts?day=2028-02-29&limit=1&offset=2", bearer="owner"
        )
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual(page["next_offset"], 3)
        self.assertEqual(
            [(item["id"], item["is_favorite"]) for item in page["items"]],
            [(str(first.id), True)],
        )
        self.assertNotIn("albums_by_post", page)
        self.repo.list_visible.assert_not_awaited()
        self.repo.list_post_albums.assert_not_awaited()
        self.repo.favorite_ids.assert_awaited_once_with([first.id], reader_id)
