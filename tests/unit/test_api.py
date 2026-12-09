from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from loguru import logger
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from app.api.dependencies import (
    get_auth_service,
    get_comments_service,
    get_invitations_service,
)
from app.infrastructure.login_limiter import LoginLimiter
from app.services.errors import (
    CommentForbiddenError,
    CommentNotFoundError,
    InvalidInvitationError,
    InvitationConflictError,
    PostNotFoundError,
)
from main import app
from tests.http_helpers import request


class ApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.account = SimpleNamespace(
            id=uuid4(),
            login="owner",
            role="owner",
            created_at=datetime.now(UTC),
            password_hash="not public",
        )
        self.auth = AsyncMock()
        self.invitations = AsyncMock()
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_invitations_service] = lambda: self.invitations
        app.state.invitation_public_origin = "https://family.example"
        app.state.login_limiter = None
        self.addCleanup(app.dependency_overrides.clear)
        self.addCleanup(delattr, app.state, "invitation_public_origin")
        self.addCleanup(delattr, app.state, "login_limiter")

    async def test_health_is_public_and_has_no_internal_details(self) -> None:
        # The app has no startup database session in this test.
        status, _, data = await request(app, "GET", "/health")
        self.assertEqual((status, data), (200, {"status": "ok"}))

    async def test_request_logs_exclude_credentials_and_tokens(self) -> None:
        entries: list[str] = []
        sink = logger.add(entries.append, format="{message}")
        self.addCleanup(logger.remove, sink)
        self.auth.login.return_value = None
        self.auth.current_account.return_value = self.account
        self.invitations.issue.return_value = (
            "invite-sample-secret",
            datetime.now(UTC) + timedelta(hours=24),
        )

        await request(
            app,
            "POST",
            "/api/v1/auth/login?key=query-sample-secret",
            payload={"login": "owner", "password": "password-sample-secret"},
        )
        await request(
            app, "POST", "/api/v1/invitations", bearer="session-sample-secret"
        )
        logs = "".join(entries)
        self.assertIn("POST /api/v1/auth/login -> 401", logs)
        self.assertIn("POST /api/v1/invitations -> 201", logs)
        for secret in ("query", "password", "session", "invite"):
            self.assertNotIn(f"{secret}-sample-secret", logs)

    async def test_login_contract_and_safe_errors(self) -> None:
        path = "/api/v1/auth/login"
        self.auth.login.return_value = (
            "session",
            datetime.now(UTC) + timedelta(hours=1),
        )
        status, headers, data = await request(
            app, "POST", path, payload={"login": "owner", "password": "test-secret"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        assert isinstance(data, dict)
        self.assertEqual(set(data), {"access_token", "token_type", "expires_at"})
        self.assertEqual(data["token_type"], "bearer")

        self.auth.login.return_value = None
        responses = [
            await request(
                app, "POST", path, payload={"login": login, "password": "wrong"}
            )
            for login in ("owner", "missing")
        ]
        self.assertEqual(responses[0], responses[1])
        self.assertEqual(responses[0][0], 401)

        status, _, data = await request(
            app, "POST", path, payload={"password": "test-secret"}
        )
        self.assertEqual(status, 422)
        self.assertNotIn("test-secret", str(data))
        assert isinstance(data, dict)
        self.assertEqual(set(data["detail"][0]), {"loc", "msg", "type"})

    async def test_login_still_works_when_redis_is_unavailable(self) -> None:
        client = MagicMock(spec=Redis)
        pipe = MagicMock()
        client.pipeline.return_value.__aenter__.return_value = pipe
        pipe.execute = AsyncMock(side_effect=RedisConnectionError("private address"))
        client.delete = AsyncMock(side_effect=RedisConnectionError("private address"))
        app.state.login_limiter = LoginLimiter(client, 5, 300)

        logs: list[str] = []
        sink = logger.add(logs.append, format="{message}")
        self.addCleanup(logger.remove, sink)
        path = "/api/v1/auth/login"
        payload = {"login": "private-login", "password": "private-password"}

        self.auth.login.return_value = None
        self.assertEqual((await request(app, "POST", path, payload=payload))[0], 401)
        self.auth.login.return_value = (
            "session",
            datetime.now(UTC) + timedelta(hours=1),
        )
        self.assertEqual((await request(app, "POST", path, payload=payload))[0], 200)

        entries = "".join(logs)
        self.assertIn("Redis unavailable", entries)
        for value in (*payload.values(), "private address"):
            self.assertNotIn(value, entries)

    async def test_login_limit_returns_retry_after_without_checking_password(
        self,
    ) -> None:
        client = MagicMock(spec=Redis)
        pipe = MagicMock()
        client.pipeline.return_value.__aenter__.return_value = pipe
        pipe.execute = AsyncMock(return_value=[b"5", 1201])
        app.state.login_limiter = LoginLimiter(client, 5, 300)

        status, headers, _ = await request(
            app,
            "POST",
            "/api/v1/auth/login",
            payload={"login": "owner", "password": "test-secret"},
        )
        self.assertEqual(status, 429)
        self.assertEqual(headers[b"retry-after"], b"2")
        self.auth.login.assert_not_awaited()
        pipe.incr.assert_not_called()

    async def test_comment_routes_require_session_and_validate_text(self) -> None:
        service = AsyncMock()
        app.dependency_overrides[get_comments_service] = lambda: service
        post_id, comment_id = uuid4(), uuid4()
        path = f"/api/v1/posts/{post_id}/comments"
        comment = SimpleNamespace(
            id=comment_id,
            author_id=self.account.id,
            text="Hello",
            created_at=datetime.now(UTC),
            reply_to_id=None,
        )
        self.assertEqual((await request(app, "GET", path))[0], 401)
        service.list.assert_not_awaited()

        self.auth.current_account.return_value = self.account
        service.list.return_value = [comment]
        service.create.return_value = comment
        status, headers, items = await request(app, "GET", path, bearer="session")
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        assert isinstance(items, list)
        self.assertEqual(items[0]["id"], str(comment_id))

        for text in ("   ", "a" * 1001, "bad\x00text"):
            status, _, _ = await request(
                app, "POST", path, bearer="session", payload={"text": text}
            )
            self.assertEqual(status, 422)
        service.create.assert_not_awaited()
        status, _, _ = await request(
            app, "POST", path, bearer="session", payload={"text": " Hello "}
        )
        self.assertEqual(status, 201)
        service.create.assert_awaited_once_with(
            post_id, self.account.id, "Hello", reply_to_id=None
        )

        edit_path = f"{path}/{comment_id}"
        self.assertEqual(
            (await request(app, "PATCH", edit_path, payload={"text": "Hi"}))[0], 401
        )
        self.assertEqual(
            (
                await request(
                    app, "PATCH", edit_path, bearer="session", payload={"text": " "}
                )
            )[0],
            422,
        )
        service.edit.assert_not_awaited()
        service.edit.return_value = comment
        status, headers, edited = await request(
            app, "PATCH", edit_path, bearer="session", payload={"text": " Hello "}
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(edited, items[0])
        service.edit.assert_awaited_once_with(
            post_id, comment_id, self.account.id, "Hello"
        )

        read_path = f"{path}/{comment_id}/read"
        self.assertEqual((await request(app, "PUT", read_path))[0], 401)
        service.mark_read.assert_not_awaited()
        status, _, body = await request(app, "PUT", read_path, bearer="session")
        self.assertEqual((status, body), (204, None))
        service.mark_read.assert_awaited_once_with(post_id, comment_id, self.account.id)

        for error, expected in (
            (CommentForbiddenError, 403),
            (CommentNotFoundError, 404),
            (PostNotFoundError, 404),
        ):
            service.delete.side_effect = error
            status, _, _ = await request(
                app, "DELETE", f"{path}/{comment_id}", bearer="session"
            )
            self.assertEqual(status, expected)

    async def test_me_and_logout(self) -> None:
        self.assertEqual((await request(app, "GET", "/api/v1/me"))[0], 401)
        self.auth.current_account.return_value = self.account
        status, headers, data = await request(
            app, "GET", "/api/v1/me", bearer="session"
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        assert isinstance(data, dict)
        self.assertEqual(set(data), {"id", "login", "role", "created_at"})
        self.auth.logout.return_value = True
        status, _, data = await request(
            app, "POST", "/api/v1/auth/logout", bearer="session"
        )
        self.assertEqual(status, 204)
        self.assertIsNone(data)
        self.auth.logout.assert_awaited_once_with("session")

        self.auth.current_account.return_value = None
        status, headers, _ = await request(app, "GET", "/api/v1/me", bearer="session")
        self.assertEqual(status, 401)
        self.assertEqual(headers[b"www-authenticate"], b"Bearer")

    async def test_issue_requires_owner_and_does_not_cache_token(self) -> None:
        path = "/api/v1/invitations"
        self.assertEqual((await request(app, "POST", path))[0], 401)
        self.auth.current_account.return_value = self.account
        self.account.role = "member"
        self.assertEqual((await request(app, "POST", path, bearer="session"))[0], 403)
        self.invitations.issue.assert_not_awaited()

        self.account.role = "owner"
        self.invitations.issue.return_value = (
            "invite-token",
            datetime.now(UTC) + timedelta(hours=24),
        )
        status, headers, data = await request(app, "POST", path, bearer="session")
        self.assertEqual(status, 201)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        assert isinstance(data, dict)
        self.assertEqual(
            data["invite_url"], "https://family.example/invite#token=invite-token"
        )
        self.invitations.issue.side_effect = InvitationConflictError
        self.assertEqual((await request(app, "POST", path, bearer="session"))[0], 409)

    async def test_accept_returns_account_without_session(self) -> None:
        path = "/api/v1/invitations/accept"
        payload = {
            "token": "invite-token",
            "login": "member",
            "password": "test-secret",
        }
        self.account.role = "member"
        self.invitations.accept.return_value = self.account
        status, _, data = await request(app, "POST", path, payload=payload)
        self.assertEqual(status, 201)
        assert isinstance(data, dict)
        self.assertEqual(set(data), {"id", "login", "role", "created_at"})
        self.assertEqual(data["role"], "member")

        for error, expected in (
            (InvalidInvitationError, 400),
            (InvitationConflictError, 409),
        ):
            with self.subTest(error=error.__name__):
                self.invitations.accept.side_effect = error
                self.assertEqual(
                    (await request(app, "POST", path, payload=payload))[0], expected
                )
