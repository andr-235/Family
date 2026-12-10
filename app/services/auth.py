from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.logger import logger
from app.core.utils.credentials import normalize_login
from app.core.utils.passwords import hash_password
from app.core.utils.tokens import generate_token, hash_token
from app.infrastructure.login_limiter import LoginLimiter
from app.models.account import Account
from app.repositories.accounts import AccountsRepository
from app.repositories.sessions import SessionsRepository
from app.services.errors import (
    InvalidCredentialsError,
    InvalidSessionError,
    LoginRateLimitError,
    WrongCurrentPasswordError,
)


@dataclass(frozen=True, slots=True)
class AccountSession:
    id: UUID
    created_at: datetime
    expires_at: datetime
    current: bool


class AuthService:
    def __init__(
        self,
        *,
        accounts: AccountsRepository,
        sessions: SessionsRepository,
        verify_password: Callable[[str, str | None], Awaitable[bool]],
        begin: Callable[[], AbstractAsyncContextManager[object]],
        session_ttl: timedelta,
        limiter: LoginLimiter | None = None,
        sessions_changed: Callable[[], None] | None = None,
    ) -> None:
        if session_ttl <= timedelta(0):
            # The message is diagnostic only: callers validate their own input.
            raise ValueError("Session TTL must be positive")  # pragma: no mutate

        self._accounts = accounts
        self._sessions = sessions
        self.verify_password = verify_password
        self.begin = begin
        self.session_ttl = session_ttl
        self._limiter = limiter
        self._sessions_changed = sessions_changed

    async def login(self, login: str, password: str) -> tuple[str, datetime]:
        limiter = self._limiter
        if limiter is not None:
            retry_after = await limiter.retry_after(login)
            if retry_after is not None:
                raise LoginRateLimitError(retry_after)

        result = await self._create_session(login, password)
        if result is None:
            if limiter is not None:
                await limiter.record_failure(login)
            raise InvalidCredentialsError
        if limiter is not None:
            await limiter.reset(login)
        return result

    async def _create_session(
        self, login: str, password: str
    ) -> tuple[str, datetime] | None:
        async with self.begin():
            # Serialize password verification with password changes and revocation.
            account = await self._accounts.get_by_login(
                normalize_login(login), lock=True
            )
            # None tells the verifier to do equivalent work with a dummy hash.
            password_hash = account.password_hash if account is not None else None
            valid = await self.verify_password(password, password_hash)
            if account is None or not valid:
                return None

            token = generate_token()
            created_at = datetime.now(UTC)
            expires_at = created_at + self.session_ttl
            await self._sessions.create(
                account.id, hash_token(token), created_at, expires_at
            )

        logger.info("Session created | account_id={}", account.id)  # pragma: no mutate
        return token, expires_at

    async def current_account(self, token: str) -> Account | None:
        async with self.begin():
            return await self._sessions.get_active_account(
                hash_token(token), datetime.now(UTC)
            )

    async def active_sessions(self, token: str) -> list[AccountSession]:
        async with self.begin():
            now = datetime.now(UTC)
            active = await self._sessions.active_ids(hash_token(token), now)
            if active is None:
                raise InvalidSessionError
            current_id, account_id = active
            sessions = await self._sessions.list_active(account_id, now)
            if not any(session_id == current_id for session_id, _, _ in sessions):
                raise InvalidSessionError
            return [
                AccountSession(session_id, created, expires, session_id == current_id)
                for session_id, created, expires in sessions
            ]

    async def change_password(
        self, token: str, current_password: str, new_password: str
    ) -> None:
        async with self.begin():
            active = await self._lock_session_account(hash_token(token))
            if active is None:
                raise InvalidSessionError
            current_id, account = active
            if not await self.verify_password(current_password, account.password_hash):
                raise WrongCurrentPasswordError
            account.password_hash = await hash_password(new_password)
            await self._sessions.delete_others(account.id, current_id)
        if self._sessions_changed is not None:
            self._sessions_changed()

    async def revoke_other_sessions(self, token: str) -> None:
        async with self.begin():
            active = await self._lock_session_account(hash_token(token))
            if active is None:
                raise InvalidSessionError
            current_id, account = active
            await self._sessions.delete_others(account.id, current_id)
        if self._sessions_changed is not None:
            self._sessions_changed()

    async def _lock_session_account(
        self, token_hash: str
    ) -> tuple[UUID, Account] | None:
        active = await self._sessions.active_ids(token_hash, datetime.now(UTC))
        if active is None:
            return None
        current_id, account_id = active
        account = await self._accounts.get_for_update(account_id)
        # Recheck after the account lock: another password change may have revoked it.
        if (
            account is None
            or await self._sessions.active_ids(token_hash, datetime.now(UTC), lock=True)
            is None
        ):
            return None
        return current_id, account

    async def logout(self, token: str) -> None:
        token_hash = hash_token(token)
        async with self.begin():
            account_id = await self._sessions.delete_active(
                token_hash, datetime.now(UTC)
            )

        if account_id is None:
            raise InvalidSessionError
        if self._sessions_changed is not None:
            self._sessions_changed()
        logger.info("Session revoked | account_id={}", account_id)
