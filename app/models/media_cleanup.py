from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PendingMediaDeletion(Base):
    __tablename__ = "media_cleanup"

    storage_key: Mapped[UUID] = mapped_column(primary_key=True)
    size_bytes: Mapped[int]
    is_video: Mapped[bool]
    attempted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
