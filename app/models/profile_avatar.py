from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, LargeBinary
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ProfileAvatar(Base):
    __tablename__ = "profile_avatars"
    __table_args__ = (
        CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 262144",
            name="ck_profile_avatars_content_size",
        ),
    )

    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[UUID]
    content: Mapped[bytes] = mapped_column(LargeBinary)
