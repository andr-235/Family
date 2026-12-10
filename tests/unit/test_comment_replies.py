from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

from sqlalchemy.dialects import postgresql
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.http.dependencies import get_auth_service, get_comments_service
from app.models.post_comment import PostComment
from app.repositories.comments import CommentsRepository
from app.services.comments import CommentsService
from app.services.errors import CommentNotFoundError
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def transaction():
    yield


class MemoryComments:
    def __init__(self) -> None:
        self.visible = {uuid4(), uuid4()}
        self.items: dict[UUID, PostComment] = {}
        self.reads: list[tuple[PostComment, UUID]] = []

    async def lock_visible_post(self, post_id: UUID) -> bool:
        return post_id in self.visible

    async def get_post_id(self, comment_id: UUID) -> UUID | None:
        comment = self.items.get(comment_id)
        return comment.post_id if comment is not None else None

    async def get(self, post_id: UUID, comment_id: UUID) -> PostComment | None:
        comment = self.items.get(comment_id)
        return comment if comment is not None and comment.post_id == post_id else None

    async def list_visible(
        self, post_id: UUID, limit: int, offset: int
    ) -> list[PostComment] | None:
        if post_id not in self.visible:
            return None
        comments = [
            comment for comment in self.items.values() if comment.post_id == post_id
        ]
        return comments[offset : offset + limit]

    def add(self, comment: PostComment) -> None:
        self.items[comment.id] = comment

    async def remove(self, comment: PostComment) -> None:
        del self.items[comment.id]

    async def mark_read(self, through: PostComment, reader_id: UUID) -> None:
        self.reads.append((through, reader_id))


class CommentRepliesApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.repo = MemoryComments()
        auth = AsyncMock()
        self.owner = uuid4()
        self.member = uuid4()
        auth.current_account.side_effect = {
            "owner": SimpleNamespace(id=self.owner),
            "member": SimpleNamespace(id=self.member),
        }.get
        self.repo_mock = Mock(spec_set=CommentsRepository, wraps=self.repo)
        self.service = CommentsService(self.repo_mock, transaction)
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_comments_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)
        self.post_id, self.other_post = self.repo.visible
        self.url = "/api/v1/comments"
        self.list_url = f"{self.url}?post_id={self.post_id}"

    async def create(
        self, bearer: str, text: str, parent_id: str | None = None
    ) -> dict:
        status, _, data = await request(
            app,
            "POST",
            self.url,
            bearer=bearer,
            payload={
                "post_id": str(self.post_id),
                "text": text,
                "reply_to_id": parent_id,
            },
        )
        self.assertEqual(status, 201)
        assert isinstance(data, dict)
        return data

    async def test_flat_replies_survive_parent_deletion_without_quoted_text(
        self,
    ) -> None:
        parent = await self.create("owner", "Original comment")
        self.assertIsNone(parent["reply_to_id"])
        by_member = await self.create("member", "Reply by member", parent["id"])
        by_owner = await self.create("owner", "Reply to own comment", parent["id"])
        self.assertEqual(by_member["author_id"], str(self.member))
        self.assertEqual(by_owner["author_id"], str(self.owner))
        self.assertEqual(by_member["reply_to_id"], parent["id"])
        self.assertEqual(by_owner["reply_to_id"], parent["id"])
        self.assertEqual(
            (await request(app, "GET", self.list_url, bearer="member"))[2],
            dict(
                items=[parent, by_member, by_owner],
                limit=20,
                offset=0,
                next_offset=None,
                previous_offset=None,
            ),
        )
        status, _, edited = await request(
            app,
            "PATCH",
            f"{self.url}/{by_member['id']}",
            bearer="member",
            payload={"text": "Updated reply"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(edited, dict(by_member, text="Updated reply"))
        self.assertEqual(
            (
                await request(
                    app, "DELETE", f"{self.url}/{parent['id']}", bearer="owner"
                )
            )[0],
            204,
        )
        status, _, remaining = await request(app, "GET", self.list_url, bearer="owner")
        self.assertEqual(status, 200)
        assert isinstance(remaining, dict)
        self.assertEqual(remaining["items"], [edited, by_owner])
        self.assertNotIn("Original comment", str(remaining))
        self.assertEqual(
            set(by_member), {"id", "author_id", "text", "created_at", "reply_to_id"}
        )

    async def test_list_comment_pages_and_reject_invalid_bounds(self) -> None:
        first = await self.create("owner", "First")
        second = await self.create("member", "Second", first["id"])
        status, _, page = await request(
            app, "GET", f"{self.list_url}&limit=1", bearer="member"
        )
        self.assertEqual(
            (status, page),
            (
                200,
                dict(
                    items=[first],
                    limit=1,
                    offset=0,
                    next_offset=1,
                    previous_offset=None,
                ),
            ),
        )
        status, _, page = await request(
            app, "GET", f"{self.list_url}&limit=1&offset=1", bearer="member"
        )
        self.assertEqual(
            (status, page),
            (
                200,
                dict(
                    items=[second],
                    limit=1,
                    offset=1,
                    next_offset=None,
                    previous_offset=0,
                ),
            ),
        )
        for params in ("limit=0", "limit=101", "offset=-1"):
            with self.subTest(params=params):
                status, _, _ = await request(
                    app, "GET", f"{self.list_url}&{params}", bearer="member"
                )
                self.assertEqual(status, 422)

    async def test_mark_read_records_comment_and_reader(self) -> None:
        parent = await self.create("owner", "Parent")
        comment_id = UUID(parent["id"])

        await self.service.mark_read(comment_id, self.member)

        self.assertEqual(
            [(item.id, reader) for item, reader in self.repo.reads],
            [(comment_id, self.member)],
        )
        with self.assertRaises(CommentNotFoundError):
            await self.service.mark_read(uuid4(), self.member)

    async def test_read_empty_page_does_not_lock_post(self) -> None:
        status, _, page = await request(
            app, "GET", f"{self.list_url}&offset=20", bearer="member"
        )
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual(page["items"], [])
        self.repo_mock.lock_visible_post.assert_not_called()
        self.repo.visible.remove(self.post_id)
        status, _, _ = await request(app, "GET", self.list_url, bearer="member")
        self.assertEqual(status, 404)
        self.repo_mock.lock_visible_post.assert_not_called()

    async def test_reply_requires_same_visible_post_and_live_parent(self) -> None:
        parent = await self.create("owner", "Parent")
        payload = {
            "post_id": str(self.post_id),
            "text": "Reply",
            "reply_to_id": parent["id"],
        }
        self.assertEqual(
            (await request(app, "POST", self.url, payload=payload))[0], 401
        )
        self.assertEqual(
            (
                await request(
                    app,
                    "POST",
                    self.url,
                    bearer="member",
                    payload={**payload, "post_id": str(self.other_post)},
                )
            )[0],
            404,
        )
        self.repo.visible.remove(self.post_id)
        self.assertEqual(
            (await request(app, "POST", self.url, bearer="member", payload=payload))[0],
            404,
        )
        self.repo.visible.add(self.post_id)
        self.assertEqual(
            (
                await request(
                    app, "DELETE", f"{self.url}/{parent['id']}", bearer="owner"
                )
            )[0],
            204,
        )
        self.assertEqual(
            (await request(app, "POST", self.url, bearer="member", payload=payload))[0],
            404,
        )
        self.assertEqual(
            (
                await request(
                    app,
                    "POST",
                    self.url,
                    bearer="member",
                    payload={**payload, "reply_to_id": "not a UUID"},
                )
            )[0],
            422,
        )
        self.assertEqual(self.repo.items, {})

    async def test_standalone_routes_require_visible_post_and_author(self) -> None:
        comment = await self.create("owner", "Original")
        path = f"{self.url}/{comment['id']}"
        self.assertEqual(
            (
                await request(
                    app, "GET", f"/api/v1/posts/{self.post_id}/comments", bearer="owner"
                )
            )[0],
            404,
        )
        self.assertEqual(
            (
                await request(
                    app, "POST", self.url, bearer="owner", payload={"text": "No post"}
                )
            )[0],
            422,
        )
        for method, payload in (("PATCH", {"text": "Edited"}), ("DELETE", None)):
            status, _, body = await request(
                app, method, path, bearer="member", payload=payload
            )
            self.assertEqual(status, 403)
            self.assertEqual(
                body, {"detail": "Только автор может изменить или удалить комментарий."}
            )
        self.repo.visible.remove(self.post_id)
        for method, url, payload in (
            ("GET", self.list_url, None),
            ("PATCH", path, {"text": "Edited"}),
            ("DELETE", path, None),
            ("PUT", f"{path}/read", None),
        ):
            self.assertEqual(
                (await request(app, method, url, bearer="owner", payload=payload))[0],
                404,
            )


class CommentRepositoryTest(IsolatedAsyncioTestCase):
    async def test_read_uses_one_snapshot_without_a_row_lock(self) -> None:
        session = AsyncMock(spec=AsyncSession)
        scalars = Mock()
        session.scalars.return_value = scalars
        repository = CommentsRepository(session)
        post_id = uuid4()
        scalars.all.return_value = [None]
        self.assertEqual(await repository.list_visible(post_id, 21, 20), [])
        session.scalars.assert_awaited_once()
        statement = session.scalars.await_args.args[0]
        sql = str(statement.compile(dialect=postgresql.dialect()))
        self.assertIn("LEFT OUTER JOIN", sql)
        self.assertIn("posts.deleted_at IS NULL", sql)
        self.assertIn("LIMIT", sql)
        self.assertIn("OFFSET", sql)
        self.assertNotIn("FOR UPDATE", sql)

        scalars.all.return_value = []
        self.assertIsNone(await repository.list_visible(post_id, 21, 20))

    async def test_post_detail_selects_a_bounded_excerpt_of_comment_ids(self) -> None:
        session = AsyncMock(spec=AsyncSession)
        comment_id = uuid4()
        session.scalars.return_value = [comment_id]
        post_id = uuid4()
        self.assertEqual(
            await CommentsRepository(session).list_ids(post_id), [comment_id]
        )
        statement = session.scalars.await_args.args[0]
        self.assertIn("LIMIT", str(statement))
        self.assertCountEqual(statement.compile().params.values(), [post_id, 100])
