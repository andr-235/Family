from contextlib import asynccontextmanager
from datetime import UTC, datetime
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from pydantic import ValidationError

from app.infrastructure.http.dependencies import get_auth_service, get_chat_service
from app.models.account import Account
from app.models.chat import ChatAttachment, ChatMessage
from app.repositories.chat import ChatRepository, ChatState
from app.schemas.chat import ChatEdit, ChatHistoryQuery, ChatMessageResponse
from app.services.auth import AuthService
from app.services.chat import ChatService
from app.services.errors import (
    ChatMessageForbiddenError,
    ChatMessageNotFoundError,
    InvalidChatMessageError,
)
from app.services.photos import PhotosService, PhotoUploadNotFoundError
from app.services.videos import VideosService
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def transaction():
    yield


class ChatContractTest(TestCase):
    def test_patch_distinguishes_omission_and_clear(self) -> None:
        self.assertEqual(ChatEdit().model_fields_set, set())
        edit = ChatEdit.model_validate({"text": "  ", "attachments": []})
        self.assertIsNone(edit.text)
        self.assertEqual(edit.media_refs(), [])
        self.assertEqual(edit.model_fields_set, {"text", "attachments"})

    def test_invalid_queries_and_attachments(self) -> None:
        photo = {"id": str(uuid4()), "type": "photo"}
        video = {"id": str(uuid4()), "type": "video"}
        for attachments in ([photo, photo], [photo, video], [video, video]):
            with (
                self.subTest(attachments=attachments),
                self.assertRaises(ValidationError),
            ):
                ChatEdit.model_validate({"attachments": attachments})
        with self.assertRaises(ValidationError):
            ChatHistoryQuery.model_validate({"before": 5, "after": 8})
        with self.assertRaises(ValidationError):
            ChatEdit(text="unacceptable\x00")


class ChatApiTest(IsolatedAsyncioTestCase):
    async def test_unavailable_photo_response_names_only_rejected_attachments(
        self,
    ) -> None:
        account = Account(id=uuid4(), role="member")
        auth = Mock(spec=AuthService)
        auth.current_account.return_value = account
        repo = Mock(spec=ChatRepository)
        repo.get.return_value = None
        photos = Mock(spec=PhotosService)
        valid, missing = uuid4(), uuid4()
        photos.claim_uploads.side_effect = PhotoUploadNotFoundError((missing,))
        chat = ChatService(repo, photos, Mock(spec=VideosService), transaction)
        overrides = {get_auth_service: lambda: auth, get_chat_service: lambda: chat}
        with patch.dict(app.dependency_overrides, overrides):
            status, _, body = await request(
                app,
                "POST",
                "/api/v1/chat/messages",
                bearer="session",
                payload={
                    "id": str(uuid4()),
                    "attachments": [
                        {"type": "photo", "id": str(id_)} for id_ in (valid, missing)
                    ],
                },
            )
        self.assertEqual(status, 404, body)
        self.assertEqual(body["unavailable_photo_ids"], [str(missing)])
        repo.add.assert_not_awaited()

    async def test_history_accepts_zero_as_start_cursor_only_after(self) -> None:
        account = Account(id=uuid4(), role="member")
        first = ChatMessage(
            id=uuid4(),
            author_id=account.id,
            position=1,
            text="Первое сообщение",
            created_at=datetime.now(UTC),
            reply=None,
            attachments=[],
        )
        auth = Mock(spec=AuthService)
        auth.current_account.return_value = account
        repo = Mock(spec=ChatRepository)
        repo.list_visible.return_value = [first]
        repo.has_relative.return_value = False
        chat = ChatService(
            repo, Mock(spec=PhotosService), Mock(spec=VideosService), transaction
        )
        path = "/api/v1/chat/messages"
        overrides = {get_auth_service: lambda: auth, get_chat_service: lambda: chat}
        with patch.dict(app.dependency_overrides, overrides):
            for query in ("before=0", "after=-1", "before=2&after=0"):
                with self.subTest(query=query):
                    status, _, _ = await request(
                        app, "GET", f"{path}?{query}", bearer="session"
                    )
                    self.assertEqual(status, 422)
            repo.list_visible.assert_not_awaited()

            status, _, body = await request(
                app, "GET", f"{path}?after=0&limit=1", bearer="session"
            )
            self.assertEqual(status, 200, body)
            self.assertEqual([item["id"] for item in body["items"]], [str(first.id)])
        repo.list_visible.assert_awaited_once_with(1, before=None, after=0)

    async def test_history_can_open_at_one_visible_message(self) -> None:
        account = Account(id=uuid4(), role="member")
        anchor = ChatMessage(
            id=uuid4(),
            author_id=account.id,
            position=71,
            text="Давнее сообщение",
            created_at=datetime.now(UTC),
            reply=None,
            attachments=[],
        )
        auth = Mock(spec=AuthService)
        auth.current_account.return_value = account
        repo = Mock(spec=ChatRepository)
        repo.get.return_value = anchor
        repo.list_visible.side_effect = [[], [anchor]]
        repo.has_relative.return_value = True
        chat = ChatService(
            repo, Mock(spec=PhotosService), Mock(spec=VideosService), transaction
        )
        path = f"/api/v1/chat/messages?around={anchor.id}&limit=1"
        overrides = {get_auth_service: lambda: auth, get_chat_service: lambda: chat}
        with patch.dict(app.dependency_overrides, overrides):
            status, _, body = await request(app, "GET", path, bearer="session")
            self.assertEqual(status, 200, body)
            self.assertEqual([item["id"] for item in body["items"]], [str(anchor.id)])
            self.assertEqual((body["older_cursor"], body["newer_cursor"]), (71, 71))
            status, _, _ = await request(
                app, "GET", path + "&after=0", bearer="session"
            )
            self.assertEqual(status, 422)
            anchor.deleted_at = datetime.now(UTC)
            status, _, _ = await request(app, "GET", path, bearer="session")
            self.assertEqual(status, 404)
        repo.state.assert_not_awaited()

    async def test_private_post_uses_account_and_reports_idempotent_response(
        self,
    ) -> None:
        account = Account(id=uuid4(), role="member")
        message = ChatMessage(
            id=uuid4(),
            author_id=account.id,
            position=1,
            text="Привет",
            created_at=datetime.now(UTC),
            reply=None,
            attachments=[],
        )
        auth = Mock(spec=AuthService)
        auth.current_account.return_value = account
        chat = Mock(spec=ChatService)
        chat.send.side_effect = [(message, True), (message, False)]
        path = "/api/v1/chat/messages"
        payload = {"id": str(message.id), "text": "Привет"}
        overrides = {get_auth_service: lambda: auth, get_chat_service: lambda: chat}
        with patch.dict(app.dependency_overrides, overrides):
            status, _, _ = await request(app, "POST", path, payload=payload)
            self.assertEqual(status, 401)
            for expected in (201, 200):
                status, headers, body = await request(
                    app, "POST", path, bearer="session", payload=payload
                )
                self.assertEqual(status, expected)
                self.assertEqual(headers[b"cache-control"], b"private, no-store")
                self.assertEqual(body["id"], payload["id"])
        chat.send.assert_awaited_with(message.id, account.id, "Привет", None, [])


class ChatServiceTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.repo = Mock(spec=ChatRepository)
        self.photos = Mock(spec=PhotosService)
        self.videos = Mock(spec=VideosService)
        self.service = ChatService(self.repo, self.photos, self.videos, transaction)
        self.author = uuid4()
        self.reader = uuid4()
        self.message = self.make_message(5)

    def make_message(self, position: int) -> ChatMessage:
        return ChatMessage(
            id=uuid4(),
            author_id=self.author,
            position=position,
            text="Пять",
            created_at=datetime.now(UTC),
            reply=None,
            attachments=[],
        )

    async def test_resend_returns_saved_row_even_when_upload_was_consumed(self) -> None:
        self.repo.get.return_value = self.message
        saved, created = await self.service.send(
            self.message.id, self.author, None, None, [("photo", uuid4())]
        )
        self.assertIs(saved, self.message)
        self.assertFalse(created)
        self.repo.lock_sends.assert_awaited_once()
        self.photos.claim_uploads.assert_not_called()
        self.repo.add.assert_not_called()
        self.message.deleted_at = datetime.now(UTC)
        with self.assertRaises(ChatMessageNotFoundError):
            await self.service.send(self.message.id, self.author, "Повтор", None, [])

    async def test_opening_page_includes_first_unread_even_with_limit_one(self) -> None:
        self.repo.state.return_value = ChatState(2, self.message.id, 0, 0)
        self.repo.get.return_value = self.message
        self.repo.list_visible = AsyncMock(side_effect=[[], [self.message]])
        self.repo.has_relative = AsyncMock(side_effect=[False, True])
        page = await self.service.page(self.reader, 1, before=None, after=None)
        self.assertEqual(page.items, [self.message])
        self.assertEqual(page.newer_cursor, 5)
        self.repo.list_visible.assert_awaited_with(1, after=4)

    async def test_denies_non_author_and_leaves_prior_media_on_claim_failure(
        self,
    ) -> None:
        photo = ChatAttachment(
            id=uuid4(),
            type="photo",
            position=1,
            storage_key=uuid4(),
            content_type="image/png",
            size_bytes=200,
        )
        self.message.attachments = [photo]
        self.repo.get.return_value = self.message
        with self.assertRaises(ChatMessageForbiddenError):
            await self.service.delete(self.message.id, self.reader)
        self.photos.claim_uploads.side_effect = PhotoUploadNotFoundError
        with self.assertRaises(PhotoUploadNotFoundError):
            await self.service.edit(
                self.message.id,
                self.author,
                text="Не сохранять",
                update_text=True,
                media=[("photo", uuid4())],
            )
        self.assertEqual(self.message.text, "Пять")
        self.assertEqual(self.message.attachments, [photo])
        self.repo.replace_attachments.assert_not_called()

    async def test_cannot_clear_the_last_content(self) -> None:
        self.repo.get.return_value = self.message
        with self.assertRaises(InvalidChatMessageError):
            await self.service.edit(
                self.message.id, self.author, text=None, update_text=True, media=[]
            )
        self.assertEqual(self.message.text, "Пять")

    async def test_cannot_use_an_outgoing_message_as_read_boundary(self) -> None:
        self.repo.get.return_value = self.message
        with self.assertRaises(ChatMessageNotFoundError):
            await self.service.mark_read(self.author, self.message.id)
        self.repo.advance_read.assert_not_called()

    async def test_publish_runs_after_commit_and_not_for_replays_or_failed_commits(
        self,
    ) -> None:
        lifecycle = []
        fail_commit = False

        @asynccontextmanager
        async def begin():
            yield
            if fail_commit:
                raise RuntimeError("commit failed")
            lifecycle.append("commit")

        service = ChatService(
            self.repo,
            self.photos,
            self.videos,
            begin,
            changed=lambda: lifecycle.append("changed"),
        )
        self.repo.get.return_value = None
        await service.send(self.message.id, self.author, "Новое", None, [])
        self.assertEqual(lifecycle, ["commit", "changed"])

        self.repo.get.return_value = self.message
        await service.send(self.message.id, self.author, "Новое", None, [])
        self.assertEqual(lifecycle, ["commit", "changed", "commit"])

        fail_commit = True
        with self.assertRaisesRegex(RuntimeError, "commit failed"):
            await service.edit(
                self.message.id,
                self.author,
                text="Не сохранено",
                update_text=True,
                media=None,
            )
        self.assertEqual(lifecycle, ["commit", "changed", "commit"])

    async def test_only_advancing_read_boundary_publishes(self) -> None:
        change = Mock()
        service = ChatService(
            self.repo, self.photos, self.videos, transaction, changed=change
        )
        self.repo.get.return_value = self.message
        self.repo.advance_read.side_effect = [True, False]
        self.repo.state.return_value = ChatState(0, None, 5, 0)
        await service.mark_read(self.reader, self.message.id)
        await service.mark_read(self.reader, self.message.id)
        change.assert_called_once()

    def test_quote_has_no_content_after_deletion(self) -> None:
        reply = self.make_message(6)
        reply.reply = self.message
        reply.reply_to_id = self.message.id
        self.message.text = None
        self.message.deleted_at = datetime.now(UTC)
        payload = ChatMessageResponse.model_validate(reply)
        assert payload.reply is not None
        self.assertTrue(payload.reply.deleted)
        self.assertIsNone(payload.reply.text)
