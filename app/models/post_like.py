from typing import Literal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

LikeType = Literal["like", "laugh", "wow", "sad"]


class PostLike(Base):
    __tablename__ = "post_likes"
    __table_args__ = (
        CheckConstraint(
            "type IN ('like', 'laugh', 'wow', 'sad')",
            name="ck_post_likes_type",
        ),
    )

    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[UUID] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    type: Mapped[LikeType] = mapped_column(String(10))
