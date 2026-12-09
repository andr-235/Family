from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from app.infrastructure.http.dependencies import (
    get_accounts_service,
    get_auth_service,
)
from app.models.post import Post
from app.repositories.accounts import AccountsRepository
from app.services.accounts import AccountsService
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
        self.unread = {}
        self.repo = Mock(spec_set=AccountsRepository)

        def visible(post_id):
            return post_id in self.posts and self.posts[post_id].deleted_at is None

        def list_favorites(account_id, limit, offset):
            return [
                (post, self.unread.get((account_id, post.id)))
                for post in self.posts.values()
                if visible(post.id) and (account_id, post.id) in saved
            ][offset : offset + limit]

        self.repo.list_favorites.side_effect = list_favorites
        self.repo.lock_post_for_favorite.side_effect = visible
        self.repo.add_favorite.side_effect = lambda account_id, post_id: saved.add(
            (account_id, post_id)
        )
        self.repo.remove_favorite.side_effect = lambda account_id, post_id: (
            saved.discard((account_id, post_id))
        )
        service = AccountsService(self.repo, transaction)
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_accounts_service] = lambda: service
        self.addCleanup(app.dependency_overrides.clear)

    async def call(
        self, method, path=FAVORITES, *, bearer: str | None = "owner", payload=None
    ):
        return await request(app, method, path, bearer=bearer, payload=payload)

    async def test_favorites_are_private_and_can_include_own_posts(self) -> None:
        target = f"{FAVORITES}/{self.post.id}"
        self.assertEqual((await self.call("GET", bearer=None))[0], 401)
        self.assertEqual(
            (await self.call("PUT", target, bearer=None, payload={"saved": True}))[0],
            401,
        )
        for _ in range(2):
            status, _, body = await self.call("PUT", target, payload={"saved": True})
            self.assertEqual((status, body), (204, None))
        result = await self.call(
            "PUT", f"{FAVORITES}/{self.owner_post.id}", payload={"saved": True}
        )
        self.assertEqual(result[0], 204)
        unread_id = uuid4()
        self.unread[self.accounts["owner"].id, self.post.id] = unread_id
        status, headers, body = await self.call("GET", f"{FAVORITES}?limit=1")
        self.repo.list_favorites.assert_awaited_once_with(
            self.accounts["owner"].id, 2, 0
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        assert isinstance(body, dict)
        self.assertEqual([item["id"] for item in body["items"]], [str(self.post.id)])
        self.assertEqual(body["items"][0]["unread_comment_id"], str(unread_id))
        self.assertIs(body["items"][0]["is_favorite"], True)
        self.assertEqual(body["next_offset"], 1)
        self.assertIsNone(body["previous_offset"])
        self.assertEqual((await self.call("GET", bearer="member"))[2]["items"], [])
        self.assertEqual(
            (await self.call("PUT", target, bearer="member", payload={"saved": False}))[
                0
            ],
            204,
        )
        self.assertTrue(self.post.pinned)
        self.assertEqual(len((await self.call("GET"))[2]["items"]), 2)
        for _ in range(2):
            status, _, body = await self.call("PUT", target, payload={"saved": False})
            self.assertEqual((status, body), (204, None))
        self.assertEqual(
            [item["id"] for item in (await self.call("GET"))[2]["items"]],
            [str(self.owner_post.id)],
        )

    async def test_hidden_post_unavailable_for_saving_and_listing(self) -> None:
        target = f"{FAVORITES}/{self.post.id}"
        self.assertEqual(
            (await self.call("PUT", target, payload={"saved": True}))[0], 204
        )
        self.post.deleted_at = datetime.now(UTC)
        self.assertEqual(
            (await self.call("PUT", target, payload={"saved": True}))[0], 404
        )
        self.assertEqual((await self.call("GET"))[2]["items"], [])
        self.assertEqual(
            (await self.call("PUT", target, payload={"saved": False}))[0], 204
        )
        self.assertEqual(
            (await self.call("PUT", f"{FAVORITES}/{uuid4()}", payload={"saved": True}))[
                0
            ],
            404,
        )

    async def test_set_requires_boolean_and_old_operations_are_gone(self) -> None:
        target = f"{FAVORITES}/{self.post.id}"
        for payload in (
            {},
            {"saved": "false"},
            {"saved": 1},
            {"saved": True, "extra": 1},
        ):
            self.assertEqual((await self.call("PUT", target, payload=payload))[0], 422)
        self.repo.add_favorite.assert_not_awaited()
        self.repo.remove_favorite.assert_not_awaited()
        paths = app.openapi()["paths"]
        self.assertNotIn(f"{FAVORITES}/state", paths)
        self.assertEqual(set(paths[f"{FAVORITES}/{{post_id}}"]), {"put"})
