from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PostPhoto(Base):
    __tablename__ = "post_photos"
    __table_args__ = (
        # Check positions after all updates, so swapping two photos is valid.
        UniqueConstraint(
            "post_id",
            "position",
            name="uq_post_photos_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint("position BETWEEN 1 AND 10", name="ck_post_photos_position"),
        CheckConstraint(
            "size_bytes BETWEEN 1 AND 20000000", name="ck_post_photos_size"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    post_id: Mapped[UUID] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    storage_key: Mapped[UUID] = mapped_column(unique=True)
    position: Mapped[int]
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int]
    sha256: Mapped[str | None] = mapped_column(String(64))
