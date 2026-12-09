from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from app.models.post import Post
from app.models.post_comment import PostComment
from app.repositories.whats_new import WhatsNewRepository
from app.services.errors import PostNotFoundError


class WhatsNewService:
    def __init__(
        self,
        repo: WhatsNewRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.repo = repo
        self.begin = begin

    async def summary(
        self, account_id: UUID, limit: int
    ) -> tuple[list[Post], list[PostComment]]:
        return await self.repo.posts(account_id, limit), await self.repo.comments(
            account_id, limit
        )

    async def mark_posts_seen(self, account_id: UUID, through_post_id: UUID) -> None:
        async with self.begin():
            if not await self.repo.mark_posts_seen(account_id, through_post_id):
                raise PostNotFoundError
