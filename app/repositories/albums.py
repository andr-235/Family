from uuid import UUID

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.album import Album, AlbumPost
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
                AlbumPost.album_id,
                Post.id.label("post_id"),
                PostPhoto.id.label("photo_id"),
                func.row_number()
                .over(
                    partition_by=AlbumPost.album_id,
                    order_by=(
                        (Album.cover_photo_id == PostPhoto.id).desc().nulls_last(),
                        Post.created_at.desc(),
                        Post.id.desc(),
                        PostPhoto.position,
                    ),
                )
                .label("rank"),
            )
            .select_from(AlbumPost)
            .join(Album, Album.id == AlbumPost.album_id)
            .join(Post, Post.id == AlbumPost.post_id)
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
            .join(AlbumPost, AlbumPost.post_id == PostPhoto.post_id)
            .where(
                PostPhoto.id == photo_id,
                AlbumPost.post_id == post,
                AlbumPost.album_id == album_id,
            )
        )
        return photo is not None

    async def list_candidates(
        self, author_id: UUID, limit: int, offset: int
    ) -> list[tuple[Post, Album | None]]:
        if offset > 2**63 - 1:
            return []
        rows = await self.session.execute(
            select(Post, Album)
            .outerjoin(AlbumPost, AlbumPost.post_id == Post.id)
            .outerjoin(Album, AlbumPost.album_id == Album.id)
            .where(Post.author_id == author_id, Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(Post.created_at.desc(), Post.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [(post, album) for post, album in rows]

    async def lock_post_authors(self, post_ids: list[UUID]) -> dict[UUID, UUID]:
        rows = await self.session.execute(
            select(Post.id, Post.author_id)
            .where(Post.id.in_(post_ids), Post.deleted_at.is_(None))
            .order_by(Post.id)
            .with_for_update()
        )
        return {post_id: author_id for post_id, author_id in rows}

    async def assigned_elsewhere(self, post_ids: list[UUID], album_id: UUID) -> bool:
        found = await self.session.scalar(
            select(AlbumPost.post_id)
            .where(AlbumPost.post_id.in_(post_ids), AlbumPost.album_id != album_id)
            .limit(1)
        )
        return found is not None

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
