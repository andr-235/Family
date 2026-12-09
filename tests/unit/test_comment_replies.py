from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

from app.api.dependencies import get_auth_service, get_comments_service
from app.models.post_comment import PostComment
from app.repositories.comments import CommentsRepository
from app.services.comments import CommentsService
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def transaction():
    yield


class MemoryComments:
    def __init__(self) -> None:
        self.visible = {uuid4(), uuid4()}
        self.items: dict[UUID, PostComment] = {}

    async def lock_visible_post(self, post_id: UUID) -> bool:
        return post_id in self.visible

    async def get(self, post_id: UUID, comment_id: UUID) -> PostComment | None:
        comment = self.items.get(comment_id)
        return comment if comment is not None and comment.post_id == post_id else None

    async def list(self, post_id: UUID) -> list[PostComment]:
        return [
            comment for comment in self.items.values() if comment.post_id == post_id
        ]

    def add(self, comment: PostComment) -> None:
        self.items[comment.id] = comment

    async def remove(self, comment: PostComment) -> None:
        del self.items[comment.id]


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
        service = CommentsService(
            Mock(spec_set=CommentsRepository, wraps=self.repo), transaction
        )
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_comments_service] = lambda: service
        self.addCleanup(app.dependency_overrides.clear)
        self.post_id, self.other_post = self.repo.visible
        self.url = f"/api/v1/posts/{self.post_id}/comments"

    async def create(
        self, bearer: str, text: str, parent_id: str | None = None
    ) -> dict:
        status, _, data = await request(
            app,
            "POST",
            self.url,
            bearer=bearer,
            payload={"text": text, "reply_to_id": parent_id},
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
            (await request(app, "GET", self.url, bearer="member"))[2],
            [parent, by_member, by_owner],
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
        status, _, remaining = await request(app, "GET", self.url, bearer="owner")
        self.assertEqual((status, remaining), (200, [edited, by_owner]))
        self.assertNotIn("Original comment", str(remaining))
        self.assertEqual(
            set(by_member), {"id", "author_id", "text", "created_at", "reply_to_id"}
        )

    async def test_reply_requires_same_visible_post_and_live_parent(self) -> None:
        parent = await self.create("owner", "Parent")
        payload = {"text": "Reply", "reply_to_id": parent["id"]}
        self.assertEqual(
            (await request(app, "POST", self.url, payload=payload))[0], 401
        )
        self.assertEqual(
            (
                await request(
                    app,
                    "POST",
                    f"/api/v1/posts/{self.other_post}/comments",
                    bearer="member",
                    payload=payload,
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
                    payload={"text": "Reply", "reply_to_id": "not a UUID"},
                )
            )[0],
            422,
        )
        self.assertEqual(self.repo.items, {})
