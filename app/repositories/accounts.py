from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account


class AccountsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_login(self, login: str) -> Account | None:
        stmt = select(Account).where(Account.login == login)
        result = await self._session.scalars(stmt)
        return result.one_or_none()
