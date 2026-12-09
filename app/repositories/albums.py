from uuid import UUID

from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.album import Album, AlbumMembership
from app.models.post import Post
from app.models.post_photo import PostPhoto


class AlbumsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, album: Album) -> None:
        self.session.add(album)

    async def list(self) -> list[tuple[Album, UUID | None, UUID | None]]:
        covers = (
            select(
                AlbumMembership.album_id,
                Post.id.label("post_id"),
                PostPhoto.id.label("photo_id"),
                func.row_number()
                .over(
                    partition_by=AlbumMembership.album_id,
                    order_by=(
                        (Album.cover_photo_id == PostPhoto.id).desc().nulls_last(),
                        Post.created_at.desc(),
                        Post.id.desc(),
                        PostPhoto.position,
                    ),
                )
                .label("rank"),
            )
            .select_from(AlbumMembership)
            .join(Album, Album.id == AlbumMembership.album_id)
            .join(Post, Post.id == AlbumMembership.post_id)
            .join(PostPhoto, PostPhoto.post_id == Post.id)
            .where(Post.deleted_at.is_(None))
            .subquery()
        )
        rows = await self.session.execute(
            select(Album, covers.c.post_id, covers.c.photo_id)
            .outerjoin(covers, and_(covers.c.album_id == Album.id, covers.c.rank == 1))
            .order_by(Album.name, Album.id)
        )
        return [(album, post_id, photo_id) for album, post_id, photo_id in rows]

    async def exists(self, album_id: UUID) -> bool:
        return await self.session.get(Album, album_id) is not None

    async def lock(self, album_id: UUID) -> Album | None:
        return await self.session.scalar(
            select(Album).where(Album.id == album_id).with_for_update()
        )

    async def remove(self, album: Album) -> None:
        await self.session.delete(album)

    async def list_posts(self, album_id: UUID, limit: int, offset: int) -> list[Post]:
        rows = await self.session.scalars(
            select(Post)
            .join(AlbumMembership, Post.id == AlbumMembership.post_id)
            .where(AlbumMembership.album_id == album_id, Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def lock_cover_photo(self, album_id: UUID, photo_id: UUID) -> bool:
        post = await self.session.scalar(
            select(Post.id)
            .join(PostPhoto, PostPhoto.post_id == Post.id)
            .where(PostPhoto.id == photo_id, Post.deleted_at.is_(None))
            .with_for_update(of=Post)
        )
        if post is None:
            return False
        photo = await self.session.scalar(
            select(PostPhoto.id)
            .join(AlbumMembership, AlbumMembership.post_id == PostPhoto.post_id)
            .where(
                PostPhoto.id == photo_id,
                AlbumMembership.post_id == post,
                AlbumMembership.album_id == album_id,
            )
        )
        return photo is not None

    async def get_assignment(self, post_id: UUID) -> AlbumMembership | None:
        return await self.session.get(AlbumMembership, post_id)

    async def clear_cover_for_post(self, album_id: UUID, post_id: UUID) -> None:
        covers_post = (
            select(PostPhoto.id)
            .where(PostPhoto.id == Album.cover_photo_id, PostPhoto.post_id == post_id)
            .exists()
        )
        await self.session.execute(
            update(Album)
            .where(Album.id == album_id, covers_post)
            .values(cover_photo_id=None)
        )

    async def assign(self, post_id: UUID, album_id: UUID | None) -> None:
        # The source album may have been deleted, cascading its membership,
        # while the caller waited to acquire the album locks.
        assignment = await self.session.get(
            AlbumMembership, post_id, populate_existing=True
        )
        if assignment is None:
            if album_id is not None:
                self.session.add(AlbumMembership(post_id=post_id, album_id=album_id))
        elif album_id is None:
            await self.session.delete(assignment)
        else:
            assignment.album_id = album_id
