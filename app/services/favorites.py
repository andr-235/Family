from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from app.models.post import Post
from app.repositories.favorites import FavoritesRepository
from app.services.errors import PostNotFoundError


class FavoritesService:
    def __init__(
        self,
        favorites: FavoritesRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.favorites = favorites
        self.begin = begin

    async def list(self, account_id: UUID, limit: int, offset: int) -> list[Post]:
        return await self.favorites.list_posts(account_id, limit, offset)

    async def state(self, account_id: UUID, post_ids: list[UUID]) -> list[UUID]:
        return await self.favorites.saved_ids(account_id, post_ids)

    async def save(self, account_id: UUID, post_id: UUID) -> None:
        async with self.begin():
            if not await self.favorites.lock_visible_post(post_id):
                raise PostNotFoundError
            await self.favorites.save(account_id, post_id)

    async def remove(self, account_id: UUID, post_id: UUID) -> None:
        async with self.begin():
            await self.favorites.remove(account_id, post_id)
