from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class VideoUpload(Base):
    __tablename__ = "video_uploads"
    __table_args__ = (
        CheckConstraint(
            "size_bytes BETWEEN 1 AND 20000000", name="ck_video_uploads_size"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int]
    duration_ms: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
