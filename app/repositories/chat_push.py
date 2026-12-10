from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.chat import ChatRead
from app.models.push_subscription import PushSubscription
from app.models.session import LoginSession


class ChatPushRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def subscribed(self, session_id: UUID) -> bool:
        return await self.session.get(PushSubscription, session_id) is not None

    async def register(
        self, session_id: UUID, endpoint: str, p256dh: str, auth: str
    ) -> None:
        await self.session.execute(
            delete(PushSubscription).where(
                PushSubscription.session_id == session_id,
                PushSubscription.endpoint != endpoint,
            )
        )
        statement = insert(PushSubscription).values(
            session_id=session_id,
            endpoint=endpoint,
            p256dh=p256dh,
            auth=auth,
            muted_until=None,
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[PushSubscription.endpoint],
                set_={
                    "session_id": session_id,
                    "p256dh": p256dh,
                    "auth": auth,
                    "muted_until": None,
                },
            )
        )

    async def remove(self, session_id: UUID, endpoint: str | None = None) -> None:
        statement = delete(PushSubscription).where(
            PushSubscription.session_id == session_id
        )
        if endpoint is not None:
            statement = statement.where(PushSubscription.endpoint == endpoint)
        await self.session.execute(statement)

    async def presence(self, session_id: UUID, until: datetime | None) -> None:
        await self.session.execute(
            update(PushSubscription)
            .where(
                PushSubscription.session_id == session_id,
            )
            .values(muted_until=until)
        )

    async def recipients(
        self, author_id: UUID, position: int, now: datetime
    ) -> list[PushSubscription]:
        statement = (
            select(PushSubscription)
            .join(LoginSession, LoginSession.id == PushSubscription.session_id)
            .outerjoin(ChatRead, ChatRead.account_id == LoginSession.account_id)
            .where(
                LoginSession.account_id != author_id,
                LoginSession.expires_at > now,
                func.coalesce(ChatRead.last_read_position, 0) < position,
                or_(
                    PushSubscription.muted_until.is_(None),
                    PushSubscription.muted_until <= now,
                ),
            )
        )
        return list(await self.session.scalars(statement))
