from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PostComment(Base):
    __tablename__ = "post_comments"
    __table_args__ = (
        CheckConstraint(
            "char_length(text) BETWEEN 1 AND 1000",
            name="ck_post_comments_text_length",
        ),
        Index("ix_post_comments_post_order", "post_id", "created_at", "id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    text: Mapped[str] = mapped_column(Text)
    # Keep the reference after deletion without retaining any quoted text.
    reply_to_id: Mapped[UUID | None]
    read_by_other: Mapped[bool] = mapped_column(server_default=false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
