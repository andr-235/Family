from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.session import LoginSession


class SessionsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        account_id: UUID,
        token_hash: str,
        created_at: datetime,
        expires_at: datetime,
    ) -> None:
        self._session.add(
            LoginSession(
                account_id=account_id,
                token_hash=token_hash,
                created_at=created_at,
                expires_at=expires_at,
            )
        )
        await self._session.flush()

    async def get_active_account(
        self, token_hash: str, now: datetime
    ) -> Account | None:
        stmt = (
            select(Account)
            .join(LoginSession, LoginSession.account_id == Account.id)
            .where(LoginSession.token_hash == token_hash, LoginSession.expires_at > now)
        )
        return await self._session.scalar(stmt)

    async def delete_active(self, token_hash: str, now: datetime) -> UUID | None:
        stmt = (
            delete(LoginSession)
            .where(LoginSession.token_hash == token_hash, LoginSession.expires_at > now)
            .returning(LoginSession.account_id)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
