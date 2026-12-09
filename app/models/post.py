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
from app.models.post_like import PostLike
from app.models.post_photo import PostPhoto


class Post(Base):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint(
            """
            (
                video_key IS NULL
                AND video_content_type IS NULL
                AND video_size_bytes IS NULL
                AND video_duration_ms IS NULL
            )
            OR (
                video_key IS NOT NULL
                AND video_content_type IS NOT NULL
                AND video_size_bytes IS NOT NULL
                AND video_duration_ms IS NOT NULL
                AND video_content_type IN ('video/mp4', 'video/webm')
                AND video_size_bytes BETWEEN 1 AND 20000000
                AND video_duration_ms BETWEEN 1 AND 30000
            )
            """,
            name="ck_posts_video_attachment",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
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
    likes: Mapped[list[PostLike]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )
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
