from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account


class AccountsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_login(self, login: str) -> Account | None:
        stmt = select(Account).where(Account.login == login)
        result = await self._session.scalars(stmt)
        return result.one_or_none()

    async def create_owner(self, login: str, password_hash: str) -> UUID | None:
        stmt = (
            insert(Account)
            .values(login=login, password_hash=password_hash, role="owner")
            .on_conflict_do_nothing()
            .returning(Account.id)
        )
        return await self._session.scalar(stmt)
