from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, MagicMock, Mock
from uuid import uuid4

from loguru import logger
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError

from app.infrastructure.http.dependencies import (
    get_auth_service,
    get_comments_service,
    get_invitations_service,
)
from app.infrastructure.login_limiter import LoginLimiter
from app.repositories.accounts import AccountsRepository
from app.repositories.sessions import SessionsRepository
from app.services.auth import AuthService
from app.services.errors import (
    CommentForbiddenError,
    CommentNotFoundError,
    InvalidCredentialsError,
    InvalidInvitationError,
    InvitationConflictError,
    InvitationSlotTakenError,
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
        self.addCleanup(app.dependency_overrides.clear)

    def test_openapi_documents_success_and_session_for_every_route(self) -> None:
        for path, methods in app.openapi()["paths"].items():
            for method, operation in methods.items():
                with self.subTest(path=path, method=method):
                    responses = operation["responses"]
                    success = {"200", "201", "204"} & responses.keys()
                    if (path, method) == ("/api/v1/chat/messages", "post"):
                        self.assertEqual(success, {"200", "201"})
                    else:
                        self.assertEqual(len(success), 1)
                    for code in success:
                        self.assertNotEqual(
                            responses[code]["description"], "Successful Response"
                        )
                        if code == "204":
                            self.assertNotIn("content", responses[code])
                        else:
                            self.assertTrue(responses[code]["content"])
                    if operation.get("security"):
                        self.assertIn("401", responses)

    def test_openapi_groups_routes_and_keeps_public_surface_explicit(self) -> None:
        operations = [
            (method, path, operation)
            for path, methods in app.openapi()["paths"].items()
            for method, operation in methods.items()
        ]
        operation_ids = set()
        public = set()
        for method, path, operation in operations:
            with self.subTest(method=method, path=path):
                self.assertTrue(operation["tags"])
                self.assertNotIn(operation["operationId"], operation_ids)
                operation_ids.add(operation["operationId"])
                if not operation.get("security"):
                    public.add((method, path))
        self.assertEqual(
            public,
            {
                ("get", "/health"),
                ("post", "/api/v1/auth/login"),
                ("post", "/api/v1/invitations/accept"),
            },
        )

    async def test_access_log_uses_full_template_without_parameter_values(self) -> None:
        entries: list[str] = []
        sink = logger.add(entries.append, format="{message}")
        self.addCleanup(logger.remove, sink)
        post_id = uuid4()
        status, _, _ = await request(
            app, "GET", f"/api/v1/posts/{post_id}?ignored=private-marker"
        )
        self.assertEqual(status, 401)
        access_log = "".join(entries)
        self.assertIn(
            "GET /api/v1/posts/{post_id} -> 401 | response_start=", access_log
        )
        self.assertNotIn(str(post_id), access_log)
        self.assertNotIn("private-marker", access_log)

    def test_file_downloads_are_documented_as_binary(self) -> None:
        paths = app.openapi()["paths"]
        self.assertEqual(set(paths["/api/v1/photos/zip"]), {"post"})
        self.assertNotIn("/api/v1/albums/{album_id}/photos.zip", paths)
        self.assertNotIn("/api/v1/photo-archive/selection.zip", paths)
        endpoints = (
            ("/api/v1/photos/zip", "post", "application/zip"),
            ("/api/v1/export.zip", "get", "application/zip"),
            ("/api/v1/profiles/{account_id}/avatar/{revision}", "get", "image/jpeg"),
        )
        for path, method, media_type in endpoints:
            with self.subTest(path=path):
                content = paths[path][method]["responses"]["200"]["content"]
                self.assertEqual(set(content), {media_type})
                self.assertEqual(
                    content[media_type]["schema"],
                    {"type": "string", "format": "binary"},
                )

    async def test_health_is_public_and_has_no_internal_details(self) -> None:
        # The app has no startup database session in this test.
        status, headers, data = await request(app, "GET", "/health")
        self.assertEqual((status, data), (200, {"status": "ok"}))
        self.assertNotIn(b"cache-control", headers)

    async def test_no_store_defaults_apply_only_to_api_responses(self) -> None:
        for path, expected_status in (
            ("/api/v1/me", 401),
            ("/api/v1/missing", 404),
            ("/api/v1", 404),
        ):
            status, headers, _ = await request(app, "GET", path)
            self.assertEqual(status, expected_status)
            self.assertEqual(headers.get(b"cache-control"), b"private, no-store")

        for path in ("/api/v10/missing", "/static/missing"):
            status, headers, _ = await request(app, "GET", path)
            self.assertEqual(status, 404)
            self.assertNotIn(b"cache-control", headers)

        status, headers, _ = await request(
            app, "POST", "/api/v1/auth/login", payload={}
        )
        self.assertEqual(status, 422)
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")

        self.auth.logout.return_value = None
        status, headers, body = await request(
            app, "POST", "/api/v1/auth/logout", bearer="session"
        )
        self.assertEqual((status, body), (204, None))
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")

    async def test_request_logs_exclude_credentials_and_tokens(self) -> None:
        entries: list[str] = []
        sink = logger.add(entries.append, format="{message}")
        self.addCleanup(logger.remove, sink)
        self.auth.login.side_effect = InvalidCredentialsError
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
        self.assertIn(
            b"no-store",
            map(bytes.strip, headers.get(b"cache-control", b"").split(b",")),
        )
        assert isinstance(data, dict)
        self.assertEqual(set(data), {"access_token", "token_type", "expires_at"})
        self.assertEqual(data["token_type"], "bearer")

        self.auth.login.side_effect = InvalidCredentialsError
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

    def use_auth_with_limiter(self, limiter: LoginLimiter, verify: AsyncMock) -> None:
        @asynccontextmanager
        async def transaction():
            yield

        accounts = Mock(spec_set=AccountsRepository)
        accounts.get_by_login.return_value = self.account
        service = AuthService(
            accounts=accounts,
            sessions=Mock(spec_set=SessionsRepository),
            verify_password=verify,
            begin=transaction,
            session_ttl=timedelta(hours=1),
            limiter=limiter,
        )
        app.dependency_overrides[get_auth_service] = lambda: service

    async def test_login_still_works_when_redis_is_unavailable(self) -> None:
        client = MagicMock(spec=Redis)
        pipe = MagicMock()
        client.pipeline.return_value.__aenter__.return_value = pipe
        pipe.execute = AsyncMock(side_effect=RedisConnectionError("private address"))
        client.delete = AsyncMock(side_effect=RedisConnectionError("private address"))
        verify = AsyncMock(side_effect=[False, True])
        self.use_auth_with_limiter(LoginLimiter(client, 5, 300), verify)

        logs: list[str] = []
        sink = logger.add(logs.append, format="{message}")
        self.addCleanup(logger.remove, sink)
        path = "/api/v1/auth/login"
        payload = {"login": "private-login", "password": "private-password"}

        self.assertEqual((await request(app, "POST", path, payload=payload))[0], 401)
        self.assertEqual((await request(app, "POST", path, payload=payload))[0], 200)

        pipe.incr.assert_called_once()
        client.delete.assert_awaited_once()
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
        verify = AsyncMock()
        self.use_auth_with_limiter(LoginLimiter(client, 5, 300), verify)

        status, headers, _ = await request(
            app,
            "POST",
            "/api/v1/auth/login",
            payload={"login": "owner", "password": "test-secret"},
        )
        self.assertEqual(status, 429)
        self.assertEqual(headers[b"retry-after"], b"2")
        verify.assert_not_awaited()
        pipe.incr.assert_not_called()

    async def test_comment_routes_require_session_and_validate_text(self) -> None:
        service = AsyncMock()
        app.dependency_overrides[get_comments_service] = lambda: service
        post_id, comment_id = uuid4(), uuid4()
        path = "/api/v1/comments"
        list_path = f"{path}?post_id={post_id}"
        comment = SimpleNamespace(
            id=comment_id,
            author_id=self.account.id,
            text="Hello",
            created_at=datetime.now(UTC),
            reply_to_id=None,
        )
        self.assertEqual((await request(app, "GET", list_path))[0], 401)
        service.list.assert_not_awaited()

        self.auth.current_account.return_value = self.account
        service.list.return_value = [comment], None
        service.create.return_value = comment
        status, headers, items = await request(app, "GET", list_path, bearer="session")
        service.list.assert_awaited_once_with(post_id, 20, 0)
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        assert isinstance(items, dict)
        self.assertEqual(items["items"][0]["id"], str(comment_id))

        for text in ("   ", "a" * 1001, "bad\x00text"):
            status, _, _ = await request(
                app,
                "POST",
                path,
                bearer="session",
                payload={"post_id": str(post_id), "text": text},
            )
            self.assertEqual(status, 422)
        service.create.assert_not_awaited()
        status, _, _ = await request(
            app,
            "POST",
            path,
            bearer="session",
            payload={"post_id": str(post_id), "text": " Hello "},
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
        self.assertEqual(edited, items["items"][0])
        service.edit.assert_awaited_once_with(comment_id, self.account.id, "Hello")

        read_path = f"{path}/{comment_id}/read"
        self.assertEqual((await request(app, "PUT", read_path))[0], 401)
        service.mark_read.assert_not_awaited()
        status, _, body = await request(app, "PUT", read_path, bearer="session")
        self.assertEqual((status, body), (204, None))
        service.mark_read.assert_awaited_once_with(comment_id, self.account.id)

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
        self.auth.logout.return_value = None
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
            "https://family.example/invite#token=invite-token",
            datetime.now(UTC) + timedelta(hours=24),
        )
        status, headers, data = await request(app, "POST", path, bearer="session")
        self.assertEqual(status, 201)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        assert isinstance(data, dict)
        self.assertEqual(
            data["invite_url"], "https://family.example/invite#token=invite-token"
        )
        self.invitations.issue.side_effect = InvitationSlotTakenError
        status, headers, body = await request(app, "POST", path, bearer="session")
        self.assertEqual(
            (status, body), (409, {"detail": "Место участника уже занято."})
        )
        self.assertEqual(headers[b"cache-control"], b"private, no-store")

    async def test_accept_returns_account_without_session(self) -> None:
        path = "/api/v1/invitations/accept"
        payload = {
            "token": "invite-token",
            "login": "member",
            "password": "test-secret",
        }
        self.account.role = "member"
        self.invitations.accept.return_value = self.account
        status, headers, data = await request(app, "POST", path, payload=payload)
        self.assertEqual(status, 201)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.invitations.accept.assert_awaited_once_with(
            "invite-token", "member", "test-secret"
        )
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
