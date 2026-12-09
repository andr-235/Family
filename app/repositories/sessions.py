from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.session import LoginSession

type ActiveSession = tuple[UUID, datetime, datetime]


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

    async def active_ids(
        self, token_hash: str, now: datetime, *, lock: bool = False
    ) -> tuple[UUID, UUID] | None:
        stmt = select(LoginSession.id, LoginSession.account_id).where(
            LoginSession.token_hash == token_hash, LoginSession.expires_at > now
        )
        result = await self._session.execute(stmt.with_for_update() if lock else stmt)
        row = result.one_or_none()
        return (row.id, row.account_id) if row is not None else None

    async def list_active(self, account_id: UUID, now: datetime) -> list[ActiveSession]:
        rows = await self._session.execute(
            select(LoginSession.id, LoginSession.created_at, LoginSession.expires_at)
            .where(LoginSession.account_id == account_id, LoginSession.expires_at > now)
            .order_by(LoginSession.created_at.desc(), LoginSession.id.desc())
        )
        return [(session_id, created, expires) for session_id, created, expires in rows]

    async def delete_others(self, account_id: UUID, current_id: UUID) -> None:
        await self._session.execute(
            delete(LoginSession).where(
                LoginSession.account_id == account_id, LoginSession.id != current_id
            )
        )

    async def delete_active(self, token_hash: str, now: datetime) -> UUID | None:
        stmt = (
            delete(LoginSession)
            .where(LoginSession.token_hash == token_hash, LoginSession.expires_at > now)
            .returning(LoginSession.account_id)
        )
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()
