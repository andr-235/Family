from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.core.utils.pagination import slice_offset_page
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

    async def list(
        self, post_id: UUID, limit: int, offset: int
    ) -> tuple[list[PostComment], int | None]:
        async with self.begin():
            rows = await self.comments.list_visible(post_id, limit + 1, offset)
            if rows is None:
                raise PostNotFoundError
        return slice_offset_page(rows, limit, offset)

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

    async def edit(self, comment_id: UUID, author_id: UUID, text: str) -> PostComment:
        async with self.begin():
            comment = await self._require_owned_comment(comment_id, author_id)
            comment.text = text
        return comment

    async def delete(self, comment_id: UUID, author_id: UUID) -> None:
        async with self.begin():
            comment = await self._require_owned_comment(comment_id, author_id)
            await self.comments.remove(comment)

    async def _require_owned_comment(
        self, comment_id: UUID, author_id: UUID
    ) -> PostComment:
        comment = await self._require_comment(comment_id)
        if comment.author_id != author_id:
            raise CommentForbiddenError
        return comment

    async def mark_read(self, through_id: UUID, reader_id: UUID) -> None:
        async with self.begin():
            through = await self._require_comment(through_id)
            await self.comments.mark_read(through, reader_id)

    async def _require_comment(self, comment_id: UUID) -> PostComment:
        post_id = await self.comments.get_post_id(comment_id)
        if post_id is None:
            raise CommentNotFoundError
        # Lock the post before reading the comment, as in create and post deletion.
        await self._require_visible_post(post_id)
        comment = await self.comments.get(post_id, comment_id)
        if comment is None:
            raise CommentNotFoundError
        return comment

    async def _require_visible_post(self, post_id: UUID) -> None:
        if not await self.comments.lock_visible_post(post_id):
            raise PostNotFoundError
