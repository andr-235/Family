from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime, timedelta

from loguru import logger

from app.core.utils.credentials import normalize_login
from app.core.utils.tokens import generate_token, hash_token
from app.models.account import Account
from app.repositories.accounts import AccountsRepository
from app.repositories.sessions import SessionsRepository


class AuthService:
    def __init__(
        self,
        *,
        accounts: AccountsRepository,
        sessions: SessionsRepository,
        verify_password: Callable[[str, str | None], Awaitable[bool]],
        begin: Callable[[], AbstractAsyncContextManager[object]],
        session_ttl: timedelta,
    ) -> None:
        if session_ttl <= timedelta(0):
            raise ValueError("Session TTL must be positive")

        self._accounts = accounts
        self._sessions = sessions
        self.verify_password = verify_password
        self.begin = begin
        self.session_ttl = session_ttl

    async def login(self, login: str, password: str) -> tuple[str, datetime] | None:
        async with self.begin():
            account = await self._accounts.get_by_login(normalize_login(login))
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

        logger.info("Session created | account_id={}", account.id)
        return token, expires_at

    async def current_account(self, token: str) -> Account | None:
        async with self.begin():
            return await self._sessions.get_active_account(
                hash_token(token), datetime.now(UTC)
            )

    async def logout(self, token: str) -> bool:
        token_hash = hash_token(token)
        async with self.begin():
            account_id = await self._sessions.delete_active(
                token_hash, datetime.now(UTC)
            )

        if account_id is None:
            return False
        logger.info("Session revoked | account_id={}", account_id)
        return True
