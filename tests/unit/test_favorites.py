from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from app.api.dependencies import (
    get_auth_service,
    get_favorites_service,
    get_posts_service,
)
from app.models.post import Post
from app.repositories.favorites import FavoritesRepository
from app.services.favorites import FavoritesService
from main import app
from tests.http_helpers import request

FAVORITES = "/api/v1/me/favorites"


@asynccontextmanager
async def transaction():
    yield


class FavoritesApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.accounts = {
            "owner": SimpleNamespace(id=uuid4()),
            "member": SimpleNamespace(id=uuid4()),
        }
        auth = AsyncMock()
        auth.current_account.side_effect = self.accounts.get
        self.post = Post(
            id=uuid4(),
            author_id=self.accounts["member"].id,
            text="visible post",
            created_at=datetime.now(UTC),
            photos=[],
            pinned=True,
        )
        self.owner_post = Post(
            id=uuid4(),
            author_id=self.accounts["owner"].id,
            text="own post",
            created_at=datetime.now(UTC),
            photos=[],
        )
        self.posts = {post.id: post for post in (self.post, self.owner_post)}
        saved = set()
        self.repo = Mock(spec_set=FavoritesRepository)

        def visible(post_id):
            return post_id in self.posts and self.posts[post_id].deleted_at is None

        def list_posts(account_id, limit, offset):
            return [
                post
                for post in self.posts.values()
                if visible(post.id) and (account_id, post.id) in saved
            ][offset : offset + limit]

        self.repo.list_posts.side_effect = list_posts
        self.repo.lock_visible_post.side_effect = visible
        self.repo.saved_ids.side_effect = lambda account_id, post_ids: [
            post_id
            for post_id in post_ids
            if (account_id, post_id) in saved and visible(post_id)
        ]
        self.repo.save.side_effect = lambda account_id, post_id: saved.add(
            (account_id, post_id)
        )
        self.repo.remove.side_effect = lambda account_id, post_id: saved.discard(
            (account_id, post_id)
        )
        favorites = FavoritesService(self.repo, transaction)
        posts_service = SimpleNamespace(unread_comments=AsyncMock(return_value={}))
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_favorites_service] = lambda: favorites
        app.dependency_overrides[get_posts_service] = lambda: posts_service
        self.addCleanup(app.dependency_overrides.clear)

    async def call(self, method, path=FAVORITES, *, bearer: str | None = "owner"):
        return await request(app, method, path, bearer=bearer)

    async def test_favorites_are_private_and_can_include_own_posts(self) -> None:
        target = f"{FAVORITES}/{self.post.id}"
        state = f"{FAVORITES}/state?post_id={self.post.id}&post_id={self.owner_post.id}"
        self.assertEqual((await self.call("GET", bearer=None))[0], 401)
        self.assertEqual((await self.call("GET", state, bearer=None))[0], 401)
        self.assertEqual((await self.call("PUT", target, bearer=None))[0], 401)
        self.assertEqual((await self.call("DELETE", target, bearer=None))[0], 401)
        for _ in range(2):
            self.assertEqual((await self.call("PUT", target))[0], 204)
        result = await self.call("PUT", f"{FAVORITES}/{self.owner_post.id}")
        self.assertEqual(result[0], 204)
        status, headers, body = await self.call("GET", f"{FAVORITES}?limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        assert isinstance(body, dict)
        self.assertEqual([item["id"] for item in body["items"]], [str(self.post.id)])
        self.assertEqual(body["next_offset"], 1)
        self.assertIsNone(body["previous_offset"])
        self.assertEqual(
            (await self.call("GET", state))[2],
            [str(self.post.id), str(self.owner_post.id)],
        )
        self.assertEqual((await self.call("GET", state, bearer="member"))[2], [])
        self.assertEqual(
            (await self.call("GET", bearer="member"))[2],
            {
                "items": [],
                "limit": 20,
                "offset": 0,
                "next_offset": None,
                "previous_offset": None,
            },
        )
        self.assertEqual((await self.call("DELETE", target, bearer="member"))[0], 204)
        self.assertTrue(self.post.pinned)
        self.assertEqual(
            (await self.call("GET", state))[2],
            [str(self.post.id), str(self.owner_post.id)],
        )
        for _ in range(2):
            self.assertEqual((await self.call("DELETE", target))[0], 204)
        self.assertEqual((await self.call("GET", state))[2], [str(self.owner_post.id)])

    async def test_hidden_post_unavailable_for_saving_and_listing(self) -> None:
        target = f"{FAVORITES}/{self.post.id}"
        state = f"{FAVORITES}/state?post_id={self.post.id}"
        self.assertEqual((await self.call("PUT", target))[0], 204)
        self.post.deleted_at = datetime.now(UTC)
        self.assertEqual((await self.call("PUT", target))[0], 404)
        self.assertEqual((await self.call("GET", state))[2], [])
        self.assertEqual(
            (await self.call("GET"))[2],
            {
                "items": [],
                "limit": 20,
                "offset": 0,
                "next_offset": None,
                "previous_offset": None,
            },
        )
        self.assertEqual((await self.call("PUT", f"{FAVORITES}/{uuid4()}"))[0], 404)
        self.assertEqual(
            (await self.call("GET", f"{FAVORITES}/state?post_id=bad"))[0], 422
        )
        self.assertEqual((await self.call("GET", f"{FAVORITES}/state"))[0], 422)
