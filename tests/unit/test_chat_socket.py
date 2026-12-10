import asyncio
import json
import logging
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

from fastapi import FastAPI, WebSocket
from httpx import ASGITransport, AsyncClient
from websockets.asyncio.client import ClientConnection, connect
from websockets.exceptions import ConnectionClosedError, InvalidStatus

from app.api.chat import router
from app.core.logger import _redact_websocket_query
from app.core.utils.tokens import hash_token
from app.infrastructure.chat_events import ChatEvents
from app.infrastructure.http.chat_socket import _close
from tests.http_helpers import serve_test_socket

PATH = "/api/v1/chat/ws"
CHANGED = {"type": "chat.changed"}


class ChatSocketTest(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        app = FastAPI()
        app.include_router(router, prefix="/api/v1")
        events = ChatEvents()
        app.state.chat_events = events
        app.state.allowed_origins = ("https://family.example",)
        app.state.invitation_public_origin = "https://family.public.example"
        self.active_tokens = {hash_token("owner"), hash_token("member")}

        async def session_active(_socket: WebSocket, token_hash: str) -> bool:
            return token_hash in self.active_tokens

        self.check = self.enterContext(
            patch(
                "app.infrastructure.http.chat_socket.chat_session_active",
                side_effect=session_active,
            )
        )

        @app.post("/signal")
        async def signal() -> None:
            events.publish()
            events.publish()

        @app.post("/logout")
        async def logout() -> None:
            self.active_tokens.remove(hash_token("owner"))
            events.revalidate_sessions()

        self.http = await self.enterAsyncContext(
            AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
        )
        address = await self.enterAsyncContext(serve_test_socket(app))
        self.origin = f"http://{address}"
        self.endpoint = f"ws://{address}{PATH}"

    async def _change(self, ws: ClientConnection) -> None:
        self.assertEqual(json.loads(await asyncio.wait_for(ws.recv(), 5)), CHANGED)

    async def _policy_close(self, ws: ClientConnection) -> None:
        with self.assertRaises(ConnectionClosedError) as error:
            await asyncio.wait_for(ws.recv(), 5)
        received = error.exception.rcvd
        assert received is not None
        self.assertEqual(received.code, 1008)

    async def test_denies_missing_foreign_origin_and_query_auth(self) -> None:
        for endpoint, origin in (
            (self.endpoint, None),
            (self.endpoint, "https://foreign.example"),
            (f"{self.endpoint}?token=owner", self.origin),
        ):
            with self.subTest(endpoint=endpoint, origin=origin):
                with self.assertRaises(InvalidStatus) as error:
                    async with connect(endpoint, origin=origin, proxy=None):
                        self.fail("Unexpected WebSocket upgrade")
                self.assertEqual(error.exception.response.status_code, 403)
        self.check.assert_not_called()

    async def test_public_https_origin_when_backend_uses_plain_websocket(self) -> None:
        async with connect(
            self.endpoint, origin="https://family.public.example", proxy=None
        ) as ws:
            await ws.send('{"type":"auth","token":"member"}')
            await self._change(ws)

    async def test_invalid_frame_and_unknown_token_are_rejected(self) -> None:
        for frame in (
            '{"type":"auth","token":"unknown"}',
            '{"type":"auth","token":42}',
            '{"type":"wrong","token":"owner"}',
            b"binary",
        ):
            with self.subTest(frame=frame):
                async with connect(self.endpoint, origin=self.origin, proxy=None) as ws:
                    await ws.send(frame)
                    await self._policy_close(ws)

    async def test_wire_rejects_oversized_frame(self) -> None:
        async with connect(self.endpoint, origin=self.origin, proxy=None) as ws:
            await ws.send("x" * 1025)
            with self.assertRaises(ConnectionClosedError) as error:
                await asyncio.wait_for(ws.recv(), 5)
            received = error.exception.rcvd
            assert received is not None
            self.assertEqual(received.code, 1009)
        self.check.assert_not_called()

    async def test_first_frame_timeout(self) -> None:
        with patch("app.infrastructure.http.chat_socket._AUTH_TIMEOUT", 0.1):
            async with connect(self.endpoint, origin=self.origin, proxy=None) as ws:
                await self._policy_close(ws)
        self.check.assert_not_called()

    async def test_both_devices_and_reconnection_receive_only_invalidation(
        self,
    ) -> None:
        async with (
            connect(self.endpoint, origin=self.origin, proxy=None) as owner,
            connect(
                self.endpoint, origin="https://family.example", proxy=None
            ) as member,
        ):
            await owner.send('{"type":"auth","token":"owner"}')
            await member.send('{"type":"auth","token":"member"}')
            await self._change(owner)
            await self._change(member)
            self.assertEqual((await self.http.post("/signal")).status_code, 200)
            await self._change(owner)
            await self._change(member)
            self.assertEqual((await self.http.post("/logout")).status_code, 200)
            await self._policy_close(owner)
            await member.send("unexpected")
            await self._policy_close(member)

        async with connect(
            self.endpoint, origin=self.origin, proxy=None
        ) as reconnected:
            await reconnected.send('{"type":"auth","token":"member"}')
            await self._change(reconnected)

    async def test_idle_socket_closes_when_session_expires(self) -> None:
        with patch("app.infrastructure.http.chat_socket._SESSION_CHECK_INTERVAL", 0.05):
            async with connect(self.endpoint, origin=self.origin, proxy=None) as ws:
                await ws.send('{"type":"auth","token":"owner"}')
                await self._change(ws)
                self.active_tokens.clear()
                await self._policy_close(ws)


class CloseTimeoutTest(IsolatedAsyncioTestCase):
    async def test_close_cancels_stalled_transport(self) -> None:
        cancelled = asyncio.Event()

        async def stalled_close(**_kwargs: int) -> None:
            try:
                await asyncio.Future()
            finally:
                cancelled.set()

        socket = AsyncMock(spec=WebSocket)
        socket.close.side_effect = stalled_close
        with patch("app.infrastructure.http.chat_socket._SEND_TIMEOUT", 0.01):
            await asyncio.wait_for(_close(socket, 1013), 1)
        self.assertTrue(cancelled.is_set())
        socket.close.assert_awaited_once_with(code=1013)


class WebsocketLoggingTest(TestCase):
    def test_handshake_log_retains_status_but_omits_query(self) -> None:
        for message, tail in (
            ('%s - "WebSocket %s" [accepted]', ()),
            ('%s - "WebSocket %s" 403', ()),
            ('%s - "WebSocket %s" %d', (403,)),
        ):
            with self.subTest(message=message):
                record = logging.LogRecord(
                    "uvicorn.error",
                    logging.INFO,
                    __file__,
                    0,
                    message,
                    ("test-client", f"{PATH}?example=not-for-logs", *tail),
                    None,
                )
                self.assertTrue(_redact_websocket_query(record))
                self.assertEqual(
                    record.getMessage(), message % ("test-client", PATH, *tail)
                )


class ChatEventsTest(TestCase):
    def test_coalesces_signals_and_separates_session_checks(self) -> None:
        events = ChatEvents()
        with events.subscribe() as listener:
            events.publish()
            events.publish()
            self.assertTrue(listener.wake.is_set())
            self.assertTrue(listener.take_change())
            self.assertFalse(listener.wake.is_set())
            events.revalidate_sessions()
            self.assertTrue(listener.wake.is_set())
            self.assertFalse(listener.take_change())
        events.publish()
        self.assertFalse(listener.wake.is_set())
