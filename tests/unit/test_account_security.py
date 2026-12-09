from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from app.core.utils.tokens import hash_token
from app.infrastructure.http.dependencies import get_auth_service
from app.repositories.accounts import AccountsRepository
from app.repositories.sessions import SessionsRepository
from app.services.auth import AuthService
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def transaction():
    yield


class AccountSecurityApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        now = datetime.now(UTC)
        self.owner = SimpleNamespace(id=uuid4(), password_hash="first-fake-hash")
        self.member = SimpleNamespace(id=uuid4(), password_hash="member-fake-hash")
        self.accounts = Mock(spec_set=AccountsRepository)
        self.accounts.get_for_update.side_effect = {
            self.owner.id: self.owner,
            self.member.id: self.member,
        }.get
        self.sessions = Mock(spec_set=SessionsRepository)
        self.active = {
            hash_token("fake-current"): (
                uuid4(),
                self.owner.id,
                now - timedelta(minutes=5),
                now + timedelta(hours=1),
            ),
            hash_token("fake-other"): (
                uuid4(),
                self.owner.id,
                now - timedelta(minutes=10),
                now + timedelta(hours=1),
            ),
            hash_token("fake-member"): (
                uuid4(),
                self.member.id,
                now - timedelta(minutes=15),
                now + timedelta(hours=1),
            ),
            hash_token("fake-expired"): (
                uuid4(),
                self.owner.id,
                now - timedelta(hours=2),
                now - timedelta(hours=1),
            ),
        }

        def active_ids(digest, timestamp, *, lock=False):
            row = self.active.get(digest)
            return (row[0], row[1]) if row is not None and row[3] > timestamp else None

        def list_active(account_id, timestamp):
            return [
                (session_id, created, expires)
                for session_id, owner, created, expires in self.active.values()
                if owner == account_id and expires > timestamp
            ]

        def delete_others(account_id, current_id):
            self.active = {
                digest: row
                for digest, row in self.active.items()
                if row[1] != account_id or row[0] == current_id
            }

        self.sessions.active_ids.side_effect = active_ids
        self.sessions.list_active.side_effect = list_active
        self.sessions.delete_others.side_effect = delete_others
        self.verify = AsyncMock(
            side_effect=lambda password, hash: (
                password == "fake-original-password" and hash == "first-fake-hash"
            )
        )
        self.auth = AuthService(
            accounts=self.accounts,
            sessions=self.sessions,
            verify_password=self.verify,
            begin=transaction,
            session_ttl=timedelta(hours=1),
        )
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        self.addCleanup(app.dependency_overrides.clear)

    async def call(self, method, path, *, token="fake-current", payload=None):
        return await request(
            app, method, f"/api/v1/auth/{path}", bearer=token, payload=payload
        )

    async def test_session_list_and_logout_others_are_private(self) -> None:
        status, headers, listed = await self.call("GET", "sessions")
        self.assertEqual(status, 200)
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        assert isinstance(listed, list)
        self.assertEqual(len(listed), 2)
        for item in listed:
            self.assertEqual(set(item), {"id", "created_at", "expires_at", "current"})
        self.assertEqual([item["current"] for item in listed], [True, False])
        self.assertNotIn("fake", str(listed))
        self.assertEqual((await self.call("GET", "sessions", token=None))[0], 401)
        self.assertEqual(
            (await self.call("GET", "sessions", token="fake-expired"))[0], 401
        )
        self.assertEqual(
            (await self.call("DELETE", "sessions/others", token="fake-expired"))[0], 401
        )
        status, _, body = await self.call("DELETE", "sessions/others")
        self.assertEqual((status, body), (204, None))
        self.assertEqual(
            (await self.call("GET", "sessions", token="fake-other"))[0], 401
        )
        self.assertEqual(
            (await self.call("GET", "sessions", token="fake-member"))[0], 200
        )
        _, _, remaining = await self.call("GET", "sessions")
        self.assertEqual(remaining, [listed[0]])

    async def test_password_change_checks_current_and_retires_surplus_sessions(
        self,
    ) -> None:
        valid = {
            "current_password": "fake-original-password",
            "new_password": "fake-new-password",
        }
        with patch(
            "app.services.auth.hash_password", AsyncMock(return_value="new-fake-hash")
        ) as hasher:
            self.assertEqual(
                (await self.call("PATCH", "password", token=None, payload=valid))[0],
                401,
            )
            self.assertEqual(
                (
                    await self.call(
                        "PATCH", "password", token="fake-expired", payload=valid
                    )
                )[0],
                401,
            )
            status, _, details = await self.call(
                "PATCH", "password", payload={**valid, "new_password": "    "}
            )
            self.assertEqual(status, 422)
            self.assertNotIn(valid["current_password"], str(details))
            self.assertEqual(
                (
                    await self.call(
                        "PATCH",
                        "password",
                        payload={**valid, "current_password": "wrong"},
                    )
                )[0],
                403,
            )
            hasher.assert_not_awaited()
            self.sessions.delete_others.assert_not_awaited()
            self.assertEqual(self.owner.password_hash, "first-fake-hash")

            self.assertEqual(
                (await self.call("PATCH", "password", payload=valid))[0], 204
            )
            hasher.assert_awaited_once_with(valid["new_password"])
            self.verify.assert_awaited_with(
                valid["current_password"], "first-fake-hash"
            )
            self.assertEqual(self.owner.password_hash, "new-fake-hash")
            self.assertEqual(self.member.password_hash, "member-fake-hash")
            self.assertEqual(
                (await self.call("GET", "sessions", token="fake-other"))[0], 401
            )
            self.assertEqual(
                (await self.call("GET", "sessions", token="fake-member"))[0], 200
            )
            self.assertEqual((await self.call("GET", "sessions"))[0], 200)

    async def test_password_change_rejects_session_revoked_while_locking(self) -> None:
        token = hash_token("fake-current")
        session_id, account_id, _, _ = self.active[token]
        self.sessions.active_ids.side_effect = [(session_id, account_id), None]
        status, _, _ = await self.call(
            "PATCH",
            "password",
            payload={
                "current_password": "fake-original-password",
                "new_password": "fake-new-password",
            },
        )
        self.assertEqual(status, 401)
        self.assertEqual(self.sessions.active_ids.await_args.kwargs, {"lock": True})
        self.verify.assert_not_awaited()
        self.sessions.delete_others.assert_not_awaited()
