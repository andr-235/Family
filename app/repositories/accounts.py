from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account


class AccountsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_login(self, login: str, *, lock: bool = False) -> Account | None:
        stmt = select(Account).where(Account.login == login)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await self._session.scalars(stmt)
        return result.one_or_none()

    async def get_for_update(self, account_id: UUID) -> Account | None:
        return await self._session.get(
            Account, account_id, with_for_update=True, populate_existing=True
        )

    async def has_member(self) -> bool:
        stmt = select(Account.id).where(Account.role == "member")
        return await self._session.scalar(stmt) is not None

    async def create(
        self, login: str, password_hash: str, *, role: Literal["owner", "member"]
    ) -> Account | None:
        stmt = (
            insert(Account)
            .values(login=login, password_hash=password_hash, role=role)
            .on_conflict_do_nothing()
            .returning(Account)
        )
        return await self._session.scalar(stmt)
