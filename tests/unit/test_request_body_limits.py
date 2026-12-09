from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from app.infrastructure.http.dependencies import (
    get_accounts_service,
    get_auth_service,
    get_invitations_service,
    get_likes_service,
    get_posts_service,
)
from main import app
from tests.http_helpers import request


class SmallJsonBodyLimitsTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.auth = AsyncMock()
        self.invitations = AsyncMock()
        self.likes = AsyncMock()
        self.accounts = AsyncMock()
        self.posts = AsyncMock()
        for provider, value in (
            (get_auth_service, self.auth),
            (get_invitations_service, self.invitations),
            (get_likes_service, self.likes),
            (get_accounts_service, self.accounts),
            (get_posts_service, self.posts),
        ):
            app.dependency_overrides[provider] = lambda service=value: service
        self.addCleanup(app.dependency_overrides.clear)

    async def test_oversized_public_bodies_do_not_reach_auth_or_consume_invite(self):
        for path, payload, action in (
            (
                "/api/v1/auth/login",
                {"login": "member", "password": "x" * (16 * 1024)},
                self.auth.login,
            ),
            (
                "/api/v1/invitations/accept",
                {"token": "token", "login": "member", "password": "x" * (16 * 1024)},
                self.invitations.accept,
            ),
        ):
            with self.subTest(path=path):
                status, headers, _ = await request(app, "POST", path, payload=payload)
                self.assertEqual(status, 413)
                self.assertEqual(headers[b"cache-control"], b"private, no-store")
                action.assert_not_awaited()

    async def test_oversized_write_bodies_do_not_reach_protected_services(self):
        identifier = uuid4()
        for path, data, action in (
            (f"/api/v1/likes/posts/{identifier}", {"type": "like"}, self.likes.change),
            (
                f"/api/v1/me/favorites/{identifier}",
                {"saved": True},
                self.accounts.set_favorite,
            ),
            (f"/api/v1/posts/{identifier}/pin", {"enabled": True}, self.posts.set_pin),
        ):
            with self.subTest(path=path):
                status, headers, _ = await request(
                    app,
                    "PUT",
                    path,
                    bearer="session",
                    payload={**data, "pad": "x" * 1024},
                )
                self.assertEqual(status, 413)
                self.assertEqual(headers[b"cache-control"], b"private, no-store")
                action.assert_not_awaited()
