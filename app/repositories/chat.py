from datetime import datetime
from typing import NamedTuple
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.models.chat import ChatAttachment, ChatMessage, ChatRead
from app.repositories.media_cleanup import queue_media_cleanup


class ChatState(NamedTuple):
    unread_count: int
    first_unread_id: UUID | None
    own_read_position: int
    partner_read_position: int


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_sends(self) -> None:
        # ponytail: serialize inserts for the single family chat so no older
        # position can commit after a newer position has been marked read.
        await self.session.execute(select(func.pg_advisory_xact_lock(460971, 2)))

    async def get(self, message_id: UUID, *, lock: bool = False) -> ChatMessage | None:
        statement = (
            select(ChatMessage)
            .where(ChatMessage.id == message_id)
            .options(
                selectinload(ChatMessage.attachments), joinedload(ChatMessage.reply)
            )
        )
        if lock:
            statement = statement.with_for_update(of=ChatMessage)
        return await self.session.scalar(statement)

    async def add(self, message: ChatMessage) -> None:
        self.session.add(message)
        await self.session.flush()

    async def state(self, reader_id: UUID) -> ChatState:
        own_position = func.coalesce(
            select(ChatRead.last_read_position)
            .where(ChatRead.account_id == reader_id)
            .scalar_subquery(),
            0,
        )
        partner_position = func.coalesce(
            select(func.max(ChatRead.last_read_position))
            .where(ChatRead.account_id != reader_id)
            .scalar_subquery(),
            0,
        )
        unread = (
            ChatMessage.deleted_at.is_(None),
            ChatMessage.author_id != reader_id,
            ChatMessage.position > own_position,
        )
        result = await self.session.execute(
            select(
                select(func.count())
                .select_from(ChatMessage)
                .where(*unread)
                .scalar_subquery(),
                select(ChatMessage.id)
                .where(*unread)
                .order_by(ChatMessage.position)
                .limit(1)
                .scalar_subquery(),
                own_position,
                partner_position,
            )
        )
        return ChatState(*result.one())

    async def list_visible(
        self, limit: int, *, before: int | None = None, after: int | None = None
    ) -> list[ChatMessage]:
        statement = select(ChatMessage).where(ChatMessage.deleted_at.is_(None))
        order = ChatMessage.position.desc()
        if before is not None:
            statement = statement.where(ChatMessage.position < before)
        if after is not None:
            statement = statement.where(ChatMessage.position > after)
            order = ChatMessage.position.asc()
        rows = await self.session.scalars(
            statement.options(
                selectinload(ChatMessage.attachments), joinedload(ChatMessage.reply)
            )
            .order_by(order)
            .limit(limit)
        )
        return list(rows)

    async def has_relative(self, boundary: int, *, older: bool) -> bool:
        relation = (
            ChatMessage.position < boundary
            if older
            else ChatMessage.position > boundary
        )
        statement = select(ChatMessage.id).where(
            ChatMessage.deleted_at.is_(None), relation
        )
        return bool(await self.session.scalar(select(statement.exists())))

    async def advance_read(self, account_id: UUID, position: int) -> bool:
        statement = insert(ChatRead).values(
            account_id=account_id, last_read_position=position
        )
        updated = await self.session.scalar(
            statement.on_conflict_do_update(
                index_elements=[ChatRead.account_id],
                set_={"last_read_position": statement.excluded.last_read_position},
                where=ChatRead.last_read_position
                < statement.excluded.last_read_position,
            ).returning(ChatRead.account_id)
        )
        return updated is not None

    async def replace_attachments(
        self, message: ChatMessage, attachments: list[ChatAttachment], now: datetime
    ) -> None:
        remaining = {item.storage_key for item in attachments}
        queue_media_cleanup(
            self.session,
            {
                item.storage_key: (item.size_bytes, item.type == "video")
                for item in message.attachments
                if item.storage_key not in remaining
            },
            now,
        )
        message.attachments.clear()
        await self.session.flush()
        message.attachments.extend(attachments)
