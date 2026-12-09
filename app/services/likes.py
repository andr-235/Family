from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from app.models.post_like import LikeType
from app.repositories.likes import LikesRepository
from app.services.errors import OwnPostLikeError, PostNotFoundError


class LikesService:
    def __init__(
        self,
        repo: LikesRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.repo = repo
        self.begin = begin

    async def change(
        self, post_id: UUID, account_id: UUID, type_: LikeType | None
    ) -> None:
        async with self.begin():
            author_id = await self.repo.lock_visible_post_author(post_id)
            if author_id is None:
                raise PostNotFoundError
            if author_id == account_id:
                raise OwnPostLikeError
            if type_ is None:
                await self.repo.remove_post_like(post_id, account_id)
            else:
                await self.repo.set_post_like(post_id, account_id, type_)
