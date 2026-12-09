from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.models.post_comment import PostComment
from app.repositories.comments import CommentsRepository
from app.services.errors import (
    CommentForbiddenError,
    CommentNotFoundError,
    PostNotFoundError,
)


class CommentsService:
    def __init__(
        self,
        comments: CommentsRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.comments = comments
        self.begin = begin

    async def list(self, post_id: UUID) -> list[PostComment]:
        async with self.begin():
            await self._require_visible_post(post_id)
            return await self.comments.list(post_id)

    async def create(
        self,
        post_id: UUID,
        author_id: UUID,
        text: str,
        *,
        reply_to_id: UUID | None = None,
    ) -> PostComment:
        async with self.begin():
            await self._require_visible_post(post_id)
            if (
                reply_to_id is not None
                and await self.comments.get(post_id, reply_to_id) is None
            ):
                raise CommentNotFoundError
            comment = PostComment(
                id=uuid4(),
                post_id=post_id,
                author_id=author_id,
                text=text,
                reply_to_id=reply_to_id,
                created_at=datetime.now(UTC),
            )
            self.comments.add(comment)
        return comment

    async def edit(
        self, post_id: UUID, comment_id: UUID, author_id: UUID, text: str
    ) -> PostComment:
        async with self.begin():
            comment = await self._require_owned_comment(post_id, comment_id, author_id)
            comment.text = text
        return comment

    async def delete(self, post_id: UUID, comment_id: UUID, author_id: UUID) -> None:
        async with self.begin():
            comment = await self._require_owned_comment(post_id, comment_id, author_id)
            await self.comments.remove(comment)

    async def _require_owned_comment(
        self, post_id: UUID, comment_id: UUID, author_id: UUID
    ) -> PostComment:
        await self._require_visible_post(post_id)
        comment = await self.comments.get(post_id, comment_id)
        if comment is None:
            raise CommentNotFoundError
        if comment.author_id != author_id:
            raise CommentForbiddenError
        return comment

    async def mark_read(self, post_id: UUID, through_id: UUID, reader_id: UUID) -> None:
        async with self.begin():
            await self._require_visible_post(post_id)
            through = await self.comments.get(post_id, through_id)
            if through is None:
                raise CommentNotFoundError
            await self.comments.mark_read(through, reader_id)

    async def _require_visible_post(self, post_id: UUID) -> None:
        if not await self.comments.lock_visible_post(post_id):
            raise PostNotFoundError
