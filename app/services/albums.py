from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID, uuid4

from app.models.album import Album
from app.models.post import Post
from app.repositories.albums import AlbumsRepository
from app.services.errors import (
    AlbumAssignmentConflictError,
    AlbumCoverUnavailableError,
    AlbumNotFoundError,
    PostForbiddenError,
    PostNotFoundError,
)


class AlbumsService:
    def __init__(
        self,
        albums: AlbumsRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.albums = albums
        self.begin = begin

    async def create(self, name: str) -> Album:
        album = Album(id=uuid4(), name=name)
        async with self.begin():
            self.albums.add(album)
        return album

    async def list(self) -> list[tuple[Album, UUID | None, UUID | None]]:
        return await self.albums.list()

    async def rename(self, album_id: UUID, name: str) -> Album:
        async with self.begin():
            album = await self._lock_album(album_id)
            album.name = name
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

    async def posts(self, album_id: UUID, limit: int, offset: int) -> list[Post]:
        await self._require_album(album_id)
        return await self.albums.list_posts(album_id, limit, offset)

    async def set_cover(self, album_id: UUID, photo_id: UUID | None) -> None:
        async with self.begin():
            # Match the post → album lock order of membership changes.
            if photo_id is not None and not await self.albums.lock_cover_photo(
                album_id, photo_id
            ):
                raise AlbumCoverUnavailableError
            album = await self._lock_album(album_id)
            album.cover_photo_id = photo_id

    async def candidates(
        self, album_id: UUID, author_id: UUID, limit: int, offset: int
    ) -> list[tuple[Post, Album | None]]:
        await self._require_album(album_id)
        return await self.albums.list_candidates(author_id, limit, offset)

    async def add_posts(
        self, album_id: UUID, author_id: UUID, post_ids: list[UUID]
    ) -> None:
        unique_ids = list(dict.fromkeys(post_ids))
        async with self.begin():
            authors = await self.albums.lock_post_authors(unique_ids)
            await self._lock_album(album_id)
            if set(authors) != set(unique_ids):
                raise PostNotFoundError
            if any(owner != author_id for owner in authors.values()):
                raise PostForbiddenError
            if await self.albums.assigned_elsewhere(unique_ids, album_id):
                raise AlbumAssignmentConflictError
            for post_id in unique_ids:
                await self.albums.assign(post_id, album_id)

    async def get_assignment(self, post_id: UUID, author_id: UUID) -> UUID | None:
        await self._require_author(post_id, author_id)
        assignment = await self.albums.get_assignment(post_id)
        return assignment.album_id if assignment is not None else None

    async def set_assignment(
        self, post_id: UUID, author_id: UUID, album_id: UUID | None
    ) -> None:
        async with self.begin():
            await self._require_author(post_id, author_id, lock=True)
            if album_id is not None:
                await self._lock_album(album_id)
            await self.albums.assign(post_id, album_id)

    async def _require_album(self, album_id: UUID) -> None:
        if not await self.albums.exists(album_id):
            raise AlbumNotFoundError

    async def _require_author(
        self, post_id: UUID, author_id: UUID, *, lock: bool = False
    ) -> None:
        found = await self.albums.get_post_author(post_id, lock=lock)
        if found is None:
            raise PostNotFoundError
        if found != author_id:
            raise PostForbiddenError
