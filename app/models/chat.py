from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("reply_to_id != id", name="ck_chat_messages_no_self_reply"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    position: Mapped[int] = mapped_column(BigInteger, Identity(), unique=True)
    text: Mapped[str | None] = mapped_column(Text)
    reply_to_id: Mapped[UUID | None] = mapped_column(ForeignKey("chat_messages.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    edited_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reply: Mapped["ChatMessage | None"] = relationship(remote_side=[id], lazy="raise")
    attachments: Mapped[list["ChatAttachment"]] = relationship(
        order_by="ChatAttachment.position", cascade="all, delete-orphan", lazy="raise"
    )

    @property
    def deleted(self) -> bool:
        return self.deleted_at is not None


class ChatAttachment(Base):
    __tablename__ = "chat_message_attachments"
    __table_args__ = (
        UniqueConstraint("type", "id", name="uq_chat_attachment_media"),
        CheckConstraint(
            "position BETWEEN 1 AND 10", name="ck_chat_attachment_position"
        ),
        CheckConstraint(
            "(type = 'photo' AND duration_ms IS NULL) OR "
            "(type = 'video' AND duration_ms IS NOT NULL AND "
            "duration_ms BETWEEN 1 AND 30000 AND position = 1)",
            name="ck_chat_attachment_type",
        ),
        CheckConstraint(
            "size_bytes BETWEEN 1 AND 20000000", name="ck_chat_attachment_size"
        ),
    )

    message_id: Mapped[UUID] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[Literal["photo", "video"]] = mapped_column(String(5))
    id: Mapped[UUID]
    storage_key: Mapped[UUID] = mapped_column(unique=True)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int]
    duration_ms: Mapped[int | None]


class ChatRead(Base):
    __tablename__ = "chat_reads"

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    last_read_position: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("chat_messages.position")
    )
