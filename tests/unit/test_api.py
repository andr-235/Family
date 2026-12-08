import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from app.api.dependencies import get_auth_service, get_invitations_service
from app.services.errors import InvalidInvitationError, InvitationConflictError
from main import app


async def request(method, path, *, payload=None, bearer=None):
    body = json.dumps(payload).encode() if payload is not None else b""
    headers = [(b"content-type", b"application/json")] if body else []
    if bearer is not None:
        headers.append((b"authorization", b"Bearer " + bearer.encode()))

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    messages = []

    async def send(message):
        messages.append(message)

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "root_path": "",
            "query_string": b"",
            "headers": headers,
            "server": ("localhost", 8000),
            "client": ("127.0.0.1", 1),
        },
        receive,
        send,
    )
    start = messages[0]
    content = b"".join(m.get("body", b"") for m in messages[1:])
    return (
        start["status"],
        dict(start["headers"]),
        json.loads(content) if content else None,
    )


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
        self.addCleanup(app.dependency_overrides.clear)
        self.addCleanup(delattr, app.state, "invitation_public_origin")

    async def test_login_contract_and_safe_errors(self) -> None:
        path = "/api/v1/auth/login"
        self.auth.login.return_value = (
            "session",
            datetime.now(UTC) + timedelta(hours=1),
        )
        status, headers, data = await request(
            "POST", path, payload={"login": "owner", "password": "test-secret"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        assert isinstance(data, dict)
        self.assertEqual(set(data), {"access_token", "token_type", "expires_at"})
        self.assertEqual(data["token_type"], "bearer")

        self.auth.login.return_value = None
        responses = [
            await request("POST", path, payload={"login": login, "password": "wrong"})
            for login in ("owner", "missing")
        ]
        self.assertEqual(responses[0], responses[1])
        self.assertEqual(responses[0][0], 401)

        status, _, data = await request(
            "POST", path, payload={"password": "test-secret"}
        )
        self.assertEqual(status, 422)
        self.assertNotIn("test-secret", str(data))
        assert isinstance(data, dict)
        self.assertEqual(set(data["detail"][0]), {"loc", "msg", "type"})

    async def test_me_and_logout(self) -> None:
        self.assertEqual((await request("GET", "/api/v1/me"))[0], 401)
        self.auth.current_account.return_value = self.account
        status, headers, data = await request("GET", "/api/v1/me", bearer="session")
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        assert isinstance(data, dict)
        self.assertEqual(set(data), {"id", "login", "role", "created_at"})
        self.auth.logout.return_value = True
        status, _, data = await request("POST", "/api/v1/auth/logout", bearer="session")
        self.assertEqual(status, 204)
        self.assertIsNone(data)
        self.auth.logout.assert_awaited_once_with("session")

        self.auth.current_account.return_value = None
        status, headers, _ = await request("GET", "/api/v1/me", bearer="session")
        self.assertEqual(status, 401)
        self.assertEqual(headers[b"www-authenticate"], b"Bearer")

    async def test_issue_requires_owner_and_does_not_cache_token(self) -> None:
        path = "/api/v1/invitations"
        self.assertEqual((await request("POST", path))[0], 401)
        self.auth.current_account.return_value = self.account
        self.account.role = "member"
        self.assertEqual((await request("POST", path, bearer="session"))[0], 403)
        self.invitations.issue.assert_not_awaited()

        self.account.role = "owner"
        self.invitations.issue.return_value = (
            "invite-token",
            datetime.now(UTC) + timedelta(hours=24),
        )
        status, headers, data = await request("POST", path, bearer="session")
        self.assertEqual(status, 201)
        self.assertEqual(headers[b"cache-control"], b"no-store")
        assert isinstance(data, dict)
        self.assertEqual(
            data["invite_url"], "https://family.example/invite#token=invite-token"
        )
        self.invitations.issue.side_effect = InvitationConflictError
        self.assertEqual((await request("POST", path, bearer="session"))[0], 409)

    async def test_accept_returns_account_without_session(self) -> None:
        path = "/api/v1/invitations/accept"
        payload = {
            "token": "invite-token",
            "login": "member",
            "password": "test-secret",
        }
        self.account.role = "member"
        self.invitations.accept.return_value = self.account
        status, _, data = await request("POST", path, payload=payload)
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
                    (await request("POST", path, payload=payload))[0], expected
                )
