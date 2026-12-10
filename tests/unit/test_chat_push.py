import json
from base64 import urlsafe_b64encode
from datetime import UTC, datetime
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from py_vapid import Vapid

from app.core.config import PushSettings
from app.infrastructure.http.dependencies import get_auth_service, get_chat_service
from app.infrastructure.web_push import WebPushSender
from app.models.account import Account
from app.models.chat import ChatMessage
from app.services.auth import AuthService
from app.services.chat import ChatService
from main import app
from tests.http_helpers import request


class PushTransportTest(IsolatedAsyncioTestCase):
    def test_delivery_is_content_free_and_does_not_follow_redirects(self) -> None:
        key = Vapid()
        key.generate_keys()
        private_bytes = key.private_key.private_numbers().private_value.to_bytes(
            32, "big"
        )
        public_bytes = key.public_key.public_bytes(
            Encoding.X962, PublicFormat.UncompressedPoint
        )
        private = urlsafe_b64encode(private_bytes).decode().rstrip("=")
        public = urlsafe_b64encode(public_bytes).decode().rstrip("=")
        auth = urlsafe_b64encode(bytes(16)).decode().rstrip("=")
        settings = PushSettings(
            _env_file=None,
            private_key=private,
            public_key=public,
            subject="mailto:operator@example.org",
        )
        sender = WebPushSender(settings)
        provider = "https://fcm.googleapis.com/fcm/send/fixture-only"

        with patch("app.infrastructure.web_push.requests.Session") as factory:
            session = factory.return_value.__enter__.return_value
            session.post.return_value.status_code = 201
            self.assertTrue(sender.send(provider, public, auth))
            self.assertEqual(session.max_redirects, 0)
            args, kwargs = session.post.call_args
            self.assertEqual(args, (provider,))
            self.assertIsNone(kwargs["data"])
            self.assertEqual(kwargs["headers"]["Topic"], "family-chat")
            self.assertIn("Authorization", kwargs["headers"])
            factory.reset_mock()
            self.assertFalse(
                sender.send("https://family.example/not-a-push-service", public, auth)
            )
            factory.assert_not_called()


class ChatPushContractTest(IsolatedAsyncioTestCase):
    async def test_push_is_off_without_configuration(self) -> None:
        auth = Mock(spec=AuthService)
        auth.current_account.return_value = Account(id=uuid4(), role="member")
        with patch.dict(app.dependency_overrides, {get_auth_service: lambda: auth}):
            status, _, body = await request(
                app, "GET", "/api/v1/chat/push", bearer="session"
            )
        self.assertEqual(status, 200)
        self.assertEqual(body, {"public_key": None, "subscribed": False})

    async def test_only_new_messages_queue_a_content_free_push(self) -> None:
        owner_id = uuid4()
        auth = Mock(spec=AuthService)
        auth.current_account.return_value = Account(id=owner_id, role="owner")
        message = ChatMessage(
            id=uuid4(),
            author_id=owner_id,
            position=5,
            text="Private message",
            created_at=datetime.now(UTC),
            reply=None,
            attachments=[],
        )
        chat = Mock(spec=ChatService)
        chat.send.side_effect = [(message, True), (message, False)]
        chat.edit.return_value = message
        chat.delete.return_value = None
        push = Mock(notify=AsyncMock())
        overrides = {get_auth_service: lambda: auth, get_chat_service: lambda: chat}
        path = "/api/v1/chat/messages"
        with (
            patch.dict(app.dependency_overrides, overrides),
            patch.dict(app.state._state, {"chat_push": push}),
        ):
            for expected in (201, 200):
                status, _, body = await request(
                    app,
                    "POST",
                    path,
                    bearer="session",
                    payload={"id": str(message.id), "text": message.text},
                )
                self.assertEqual(status, expected, json.dumps(body))
            await request(
                app,
                "PATCH",
                f"{path}/{message.id}",
                bearer="session",
                payload={"text": "Updated"},
            )
            await request(app, "DELETE", f"{path}/{message.id}", bearer="session")
        push.notify.assert_awaited_once_with(owner_id, 5)
