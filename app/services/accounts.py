from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from app.core.utils.credentials import normalize_login
from app.core.utils.passwords import hash_password
from app.repositories.accounts import AccountsRepository


class AccountsService:
    def __init__(
        self,
        accounts: AccountsRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self._accounts = accounts
        self._begin = begin

    async def create_owner(self, login: str, password: str) -> UUID | None:
        login = normalize_login(login)
        if not login or not password.strip():
            raise ValueError("Логин и пароль не должны быть пустыми.")
        password_hash = await hash_password(password)
        async with self._begin():
            account = await self._accounts.create(login, password_hash, role="owner")
        return account.id if account is not None else None
