from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.invitation import Invitation


class InvitationsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    def add(self, invitation: Invitation) -> None:
        self._session.add(invitation)

    async def get_for_update(self, token_hash: str) -> Invitation | None:
        stmt = (
            select(Invitation)
            .where(Invitation.token_hash == token_hash)
            .with_for_update()
        )
        return await self._session.scalar(stmt)
