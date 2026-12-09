from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Album(Base):
    __tablename__ = "albums"

    id: Mapped[UUID] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    cover_photo_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "post_photos.id", name="fk_albums_cover_photo_id", ondelete="SET NULL"
        )
    )


class AlbumMembership(Base):
    __tablename__ = "album_posts"

    post_id: Mapped[UUID] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    album_id: Mapped[UUID] = mapped_column(
        ForeignKey("albums.id", ondelete="CASCADE"), index=True
    )
