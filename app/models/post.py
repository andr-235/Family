from datetime import date, datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.post_photo import PostPhoto


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint("hearted_by <> author_id", name="ck_posts_heart_not_author"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    hearted_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("accounts.id", name="fk_posts_hearted_by", ondelete="SET NULL")
    )
    text: Mapped[str | None] = mapped_column(Text)
    event_date: Mapped[date | None] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pinned: Mapped[bool] = mapped_column(default=False, server_default=false())
    video_key: Mapped[UUID | None]
    video_content_type: Mapped[str | None] = mapped_column(String(10))
    video_size_bytes: Mapped[int | None]
    video_duration_ms: Mapped[int | None]
    photos: Mapped[list[PostPhoto]] = relationship(
        cascade="all, delete-orphan",
        order_by="PostPhoto.position",
        lazy="raise",
    )


Index(
    "ix_posts_feed",
    Post.created_at.desc(),
    Post.id.desc(),
    postgresql_where=Post.deleted_at.is_(None),
)
Index("uq_posts_one_pin", Post.pinned, unique=True, postgresql_where=Post.pinned)
