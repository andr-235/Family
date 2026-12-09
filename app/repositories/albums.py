from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.album import Album, AlbumPost
from app.models.post import Post


class AlbumsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def add(self, album: Album) -> None:
        self.session.add(album)

    async def list(self) -> list[Album]:
        rows = await self.session.scalars(select(Album).order_by(Album.name, Album.id))
        return list(rows)

    async def exists(self, album_id: UUID) -> bool:
        return await self.session.get(Album, album_id) is not None

    async def list_posts(self, album_id: UUID, limit: int, offset: int) -> list[Post]:
        if offset > 2**63 - 1:
            return []
        rows = await self.session.scalars(
            select(Post)
            .join(AlbumPost, Post.id == AlbumPost.post_id)
            .where(AlbumPost.album_id == album_id, Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(rows)

    async def get_post_author(
        self, post_id: UUID, *, lock: bool = False
    ) -> UUID | None:
        query = select(Post.author_id).where(
            Post.id == post_id, Post.deleted_at.is_(None)
        )
        return await self.session.scalar(query.with_for_update() if lock else query)

    async def get_assignment(self, post_id: UUID) -> AlbumPost | None:
        return await self.session.get(AlbumPost, post_id)

    async def assign(self, post_id: UUID, album_id: UUID | None) -> None:
        assignment = await self.get_assignment(post_id)
        if assignment is None:
            if album_id is not None:
                self.session.add(AlbumPost(post_id=post_id, album_id=album_id))
        elif album_id is None:
            await self.session.delete(assignment)
        else:
            assignment.album_id = album_id
