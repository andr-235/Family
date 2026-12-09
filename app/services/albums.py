from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from uuid import UUID, uuid4

from app.core.utils.pagination import slice_offset_page
from app.models.album import Album
from app.repositories.albums import AlbumsRepository
from app.repositories.posts import PostsRepository
from app.services.errors import (
    AlbumCoverUnavailableError,
    AlbumNotFoundError,
)
from app.services.post_views import PostsPage


@dataclass(frozen=True, slots=True)
class AlbumCoverView:
    post_id: UUID
    photo_id: UUID


@dataclass(frozen=True, slots=True)
class AlbumListView:
    id: UUID
    name: str
    cover: AlbumCoverView | None


class AlbumsService:
    def __init__(
        self,
        albums: AlbumsRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
        posts: PostsRepository,
    ) -> None:
        self.albums = albums
        self.posts = posts
        self.begin = begin

    async def create(self, name: str) -> Album:
        album = Album(id=uuid4(), name=name)
        async with self.begin():
            self.albums.add(album)
        return album

    async def list(self) -> list[AlbumListView]:
        return [
            AlbumListView(
                album.id,
                album.name,
                AlbumCoverView(post_id, photo_id)
                if post_id is not None and photo_id is not None
                else None,
            )
            for album, post_id, photo_id in await self.albums.list()
        ]

    async def update(
        self,
        album_id: UUID,
        *,
        name: str | None = None,
        cover_photo_id: UUID | None = None,
        update_cover: bool = False,
    ) -> Album:
        async with self.begin():
            # Match the post → album lock order of membership changes.
            if (
                update_cover
                and cover_photo_id is not None
                and not await self.albums.lock_cover_photo(album_id, cover_photo_id)
            ):
                raise AlbumCoverUnavailableError
            album = await self._lock_album(album_id)
            if name is not None:
                album.name = name
            if update_cover:
                album.cover_photo_id = cover_photo_id
        return album

    async def delete(self, album_id: UUID) -> None:
        async with self.begin():
            album = await self._lock_album(album_id)
            await self.albums.remove(album)

    async def _lock_album(self, album_id: UUID) -> Album:
        album = await self.albums.lock(album_id)
        if album is None:
            raise AlbumNotFoundError
        return album

    async def posts_page(
        self, album_id: UUID, reader_id: UUID, *, limit: int, offset: int
    ) -> PostsPage:
        await self._require_album(album_id)
        rows = await self.albums.list_posts(album_id, limit + 1, offset)
        posts, next_offset = slice_offset_page(rows, limit, offset)
        ids = [post.id for post in posts]
        unread = await self.posts.unread_comments(ids, reader_id)
        favorites = await self.posts.favorite_ids(ids, reader_id)
        return PostsPage.from_posts(
            posts,
            limit=limit,
            offset=offset,
            next_offset=next_offset,
            unread=unread,
            favorite_ids=favorites,
        )

    async def get_assignment(self, post_id: UUID) -> UUID | None:
        assignment = await self.albums.get_assignment(post_id)
        return assignment.album_id if assignment is not None else None

    async def assign_locked_post(self, post_id: UUID, album_id: UUID | None) -> None:
        # The caller already holds the post lock. Opposite moves must take
        # album locks in the same order, regardless of source and destination.
        source_id = await self.get_assignment(post_id)
        for affected_id in sorted(
            {value for value in (source_id, album_id) if value is not None}
        ):
            if affected_id == album_id:
                await self._lock_album(affected_id)
            else:
                await self.albums.lock(affected_id)

        if source_id == album_id:
            return
        if source_id is not None:
            await self.albums.clear_cover_for_post(source_id, post_id)
        await self.albums.assign(post_id, album_id)

    async def _require_album(self, album_id: UUID) -> None:
        if not await self.albums.exists(album_id):
            raise AlbumNotFoundError
