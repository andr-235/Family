import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logger import logger
from app.core.utils.tokens import hash_token
from app.infrastructure.web_push import WebPushSender
from app.models.push_subscription import PushSubscription
from app.repositories.chat_push import ChatPushRepository
from app.repositories.sessions import SessionsRepository
from app.schemas.chat_push import PushStatus, PushSubscriptionInput
from app.services.errors import InvalidSessionError

_MUTE_LEASE = timedelta(seconds=25)


class ChatPushService:
    def __init__(
        self,
        factory: async_sessionmaker[AsyncSession],
        sender: WebPushSender,
        public_key: str,
    ) -> None:
        self.factory = factory
        self.sender = sender
        self.public_key = public_key

    async def status(self, token: str) -> PushStatus:
        async with self.factory() as session, session.begin():
            session_id = await self._active_session(session, token)
            return PushStatus(
                public_key=self.public_key,
                subscribed=await ChatPushRepository(session).subscribed(session_id),
            )

    async def register(self, token: str, subscription: PushSubscriptionInput) -> None:
        async with self.factory() as session, session.begin():
            session_id = await self._active_session(session, token, lock=True)
            await ChatPushRepository(session).register(
                session_id,
                subscription.endpoint,
                subscription.keys.p256dh,
                subscription.keys.auth,
            )

    async def remove(self, token: str) -> None:
        async with self.factory() as session, session.begin():
            session_id = await self._active_session(session, token)
            await ChatPushRepository(session).remove(session_id)

    async def presence(self, token: str, visible: bool) -> None:
        async with self.factory() as session, session.begin():
            session_id = await self._active_session(session, token)
            until = datetime.now(UTC) + _MUTE_LEASE if visible else None
            await ChatPushRepository(session).presence(session_id, until)

    async def notify(self, author_id: UUID, position: int) -> None:
        try:
            async with self.factory() as session:
                rows = await ChatPushRepository(session).recipients(
                    author_id, position, datetime.now(UTC)
                )
            await asyncio.gather(*(self._deliver(row) for row in rows))
        except Exception as error:
            logger.warning(
                "Chat push unavailable | error_type={}", type(error).__name__
            )

    async def _deliver(self, row: PushSubscription) -> None:
        try:
            if await asyncio.to_thread(
                self.sender.send, row.endpoint, row.p256dh, row.auth
            ):
                return
            async with self.factory() as session, session.begin():
                await ChatPushRepository(session).remove(row.session_id, row.endpoint)
        except Exception as error:
            logger.warning(
                "Chat push delivery failed | error_type={}", type(error).__name__
            )

    @staticmethod
    async def _active_session(
        session: AsyncSession, token: str, *, lock: bool = False
    ) -> UUID:
        active = await SessionsRepository(session).active_ids(
            hash_token(token), datetime.now(UTC), lock=lock
        )
        if active is None:
            raise InvalidSessionError
        return active[0]
