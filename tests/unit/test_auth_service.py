from contextlib import asynccontextmanager
from datetime import timedelta
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from app.core.utils.tokens import hash_token
from app.repositories.accounts import AccountsRepository
from app.repositories.sessions import SessionsRepository
from app.services.auth import AuthService
from app.services.errors import InvalidCredentialsError, LoginRateLimitError


@asynccontextmanager
async def transaction():
    yield


class AuthServiceTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.account = SimpleNamespace(id=uuid4(), password_hash="stored-hash")
        self.accounts = Mock(spec_set=AccountsRepository)
        self.sessions = Mock(spec_set=SessionsRepository)
        self.verify = AsyncMock(return_value=True)

    def service(self, *, session_ttl=timedelta(hours=2), limiter=None):
        return AuthService(
            accounts=self.accounts,
            sessions=self.sessions,
            verify_password=self.verify,
            begin=transaction,
            session_ttl=session_ttl,
            limiter=limiter,
        )

    def test_session_ttl_must_be_positive(self) -> None:
        for ttl in (timedelta(0), timedelta(seconds=-1)):
            with self.subTest(ttl=ttl), self.assertRaises(ValueError):
                self.service(session_ttl=ttl)

    async def test_login_normalizes_login_and_creates_session(self) -> None:
        self.accounts.get_by_login.return_value = self.account

        token, expires_at = await self.service().login("  Owner  ", "secret")

        self.accounts.get_by_login.assert_awaited_once_with("owner", lock=True)
        self.verify.assert_awaited_once_with("secret", "stored-hash")
        account_id, token_hash, created_at, stored_expires_at = (
            self.sessions.create.await_args.args
        )
        self.assertEqual(account_id, self.account.id)
        self.assertEqual(token_hash, hash_token(token))
        self.assertEqual(stored_expires_at, expires_at)
        self.assertEqual(expires_at - created_at, timedelta(hours=2))

    async def test_login_rejects_unknown_account_after_dummy_verification(self) -> None:
        self.accounts.get_by_login.return_value = None
        self.verify.return_value = False

        with self.assertRaises(InvalidCredentialsError):
            await self.service().login("missing", "secret")

        self.verify.assert_awaited_once_with("secret", None)
        self.sessions.create.assert_not_awaited()

    async def test_login_rejects_wrong_password_for_known_account(self) -> None:
        self.accounts.get_by_login.return_value = self.account
        self.verify.return_value = False

        with self.assertRaises(InvalidCredentialsError):
            await self.service().login("owner", "wrong")

        self.verify.assert_awaited_once_with("wrong", "stored-hash")
        self.sessions.create.assert_not_awaited()

    async def test_login_stops_before_lookup_when_rate_limited(self) -> None:
        limiter = Mock()
        limiter.retry_after = AsyncMock(return_value=42)

        with self.assertRaises(LoginRateLimitError) as raised:
            await self.service(limiter=limiter).login("owner", "secret")

        self.assertEqual(raised.exception.retry_after, 42)
        self.accounts.get_by_login.assert_not_awaited()
        self.sessions.create.assert_not_awaited()

    async def test_failed_login_is_recorded_without_resetting_the_window(self) -> None:
        limiter = Mock()
        limiter.retry_after = AsyncMock(return_value=None)
        limiter.record_failure = AsyncMock()
        limiter.reset = AsyncMock()
        self.accounts.get_by_login.return_value = None
        self.verify.return_value = False

        with self.assertRaises(InvalidCredentialsError):
            await self.service(limiter=limiter).login("owner", "secret")

        limiter.record_failure.assert_awaited_once_with("owner")
        limiter.reset.assert_not_awaited()

    async def test_successful_login_resets_the_failure_window(self) -> None:
        limiter = Mock()
        limiter.retry_after = AsyncMock(return_value=None)
        limiter.record_failure = AsyncMock()
        limiter.reset = AsyncMock()
        self.accounts.get_by_login.return_value = self.account

        await self.service(limiter=limiter).login("owner", "secret")

        limiter.reset.assert_awaited_once_with("owner")
        limiter.record_failure.assert_not_awaited()
