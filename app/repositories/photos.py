from datetime import datetime
from uuid import UUID

from sqlalchemy import bindparam, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.account import Account
from app.models.album import Album, AlbumMembership
from app.models.chat import ChatAttachment, ChatMessage
from app.models.photo_upload import PhotoUpload
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.media_cleanup import queue_media_cleanup
from app.repositories.post_queries import effective_post_date, favorite_for


class PhotosRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def lock_owner(self, owner_id: UUID) -> None:
        await self.session.scalar(
            select(Account.id).where(Account.id == owner_id).with_for_update()
        )

    async def active_count(self, owner_id: UUID, now: datetime) -> int:
        return (
            await self.session.scalar(
                select(func.count())
                .select_from(PhotoUpload)
                .where(PhotoUpload.owner_id == owner_id, PhotoUpload.expires_at > now)
            )
            or 0
        )

    def add(self, photo: PhotoUpload) -> None:
        self.session.add(photo)

    async def find(
        self, owner_id: UUID, ids: list[UUID], now: datetime, *, lock: bool = False
    ) -> list[PhotoUpload]:
        query = (
            select(PhotoUpload)
            .where(
                PhotoUpload.owner_id == owner_id,
                PhotoUpload.id.in_(ids),
                PhotoUpload.expires_at > now,
            )
            .order_by(PhotoUpload.id)
        )
        if lock:
            query = query.with_for_update()
        return list(await self.session.scalars(query))

    async def cancel_upload(
        self, owner_id: UUID, photo_id: UUID, now: datetime
    ) -> None:
        rows = await self.find(owner_id, [photo_id], now, lock=True)
        if rows:
            photo = rows[0]
            queue_media_cleanup(
                self.session, {photo.storage_key: (photo.size_bytes, False)}, now
            )
            await self.remove(photo)

    async def expired(self, now: datetime) -> list[PhotoUpload]:
        return list(
            await self.session.scalars(
                select(PhotoUpload)
                .where(PhotoUpload.expires_at <= now)
                .order_by(PhotoUpload.expires_at, PhotoUpload.id)
                .limit(100)
                .with_for_update(skip_locked=True)
            )
        )

    async def remove(self, photo: PhotoUpload) -> None:
        await self.session.delete(photo)

    async def save_photo_digests(self, digests: dict[UUID, str]) -> None:
        if not digests:
            return

        photos = PostPhoto.__table__
        statement = (
            update(photos)
            .where(photos.c.id == bindparam("photo_id"), photos.c.sha256.is_(None))
            .values(sha256=bindparam("digest"))
        )
        await self.session.execute(
            statement,
            [
                {"photo_id": photo_id, "digest": digest}
                for photo_id, digest in sorted(digests.items())
            ],
        )

    async def list_archive(
        self, reader_id: UUID, limit: int, offset: int, *, month: str | None = None
    ) -> list[tuple[Post, bool]]:
        day = effective_post_date()
        query = select(Post, favorite_for(reader_id)).where(
            Post.deleted_at.is_(None), Post.photos.any()
        )
        if month:
            year, month_number = (int(value) for value in month.split("-"))
            query = query.where(
                func.extract("year", day) == year,
                func.extract("month", day) == month_number,
            )
        rows = await self.session.execute(
            query.options(selectinload(Post.photos))
            .order_by(day.desc(), Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [(post, saved) for post, saved in rows]

    async def get_visible(self, photo_id: UUID) -> PostPhoto | ChatAttachment | None:
        photo = await self.session.scalar(
            select(PostPhoto)
            .join(Post, Post.id == PostPhoto.post_id)
            .where(PostPhoto.id == photo_id, Post.deleted_at.is_(None))
        )
        if photo is not None:
            return photo
        return await self.session.scalar(
            select(ChatAttachment)
            .join(ChatMessage, ChatMessage.id == ChatAttachment.message_id)
            .where(
                ChatAttachment.type == "photo",
                ChatAttachment.id == photo_id,
                ChatMessage.deleted_at.is_(None),
            )
        )

    async def list_visible_for_post(self, post_id: UUID) -> list[PostPhoto]:
        return list(
            await self.session.scalars(
                select(PostPhoto)
                .join(Post, Post.id == PostPhoto.post_id)
                .where(PostPhoto.post_id == post_id, Post.deleted_at.is_(None))
                .order_by(PostPhoto.position)
            )
        )

    async def album_exists(self, album_id: UUID) -> bool:
        return await self.session.get(Album, album_id) is not None

    async def album_photos(self, album_id: UUID, limit: int) -> list[PostPhoto]:
        rows = await self.session.scalars(
            select(PostPhoto)
            .join(Post, Post.id == PostPhoto.post_id)
            .join(AlbumMembership, AlbumMembership.post_id == Post.id)
            .where(AlbumMembership.album_id == album_id, Post.deleted_at.is_(None))
            .order_by(Post.created_at.desc(), Post.id.desc(), PostPhoto.position)
            .limit(limit)
        )
        return list(rows)

    async def selected_visible_photos(self, photo_ids: list[UUID]) -> list[PostPhoto]:
        rows = await self.session.scalars(
            select(PostPhoto)
            .join(Post, Post.id == PostPhoto.post_id)
            .where(PostPhoto.id.in_(photo_ids), Post.deleted_at.is_(None))
        )
        return list(rows)
