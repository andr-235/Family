import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.logger import logger
from app.core.utils.tokens import hash_token
from app.infrastructure.chat_events import ChatEvents, ChatSubscription
from app.repositories.sessions import SessionsRepository
from app.schemas.chat import ChatSocketAuth

_AUTH_TIMEOUT = 5
_SEND_TIMEOUT = 5
_SESSION_CHECK_INTERVAL = 15
_MAX_AUTH_FRAME = 1024
_CHANGED = {"type": "chat.changed"}


async def chat_session_active(socket: WebSocket, token_hash: str) -> bool:
    factory: async_sessionmaker[AsyncSession] = socket.app.state.session_factory
    async with factory() as session:
        return (
            await SessionsRepository(session).active_ids(token_hash, datetime.now(UTC))
            is not None
        )


def _origin_allowed(socket: WebSocket) -> bool:
    origins = socket.headers.getlist("origin")
    if len(origins) != 1 or socket.url.query:
        return False
    scheme = "https" if socket.url.scheme == "wss" else "http"
    same_origin = f"{scheme}://{socket.url.netloc}"
    origin = origins[0]
    return (
        origin == same_origin
        or origin == socket.app.state.invitation_public_origin
        or origin in socket.app.state.allowed_origins
    )


async def _close(socket: WebSocket, code: int) -> None:
    with suppress(TimeoutError, WebSocketDisconnect):
        async with asyncio.timeout(_SEND_TIMEOUT):
            await socket.close(code=code)


async def _authenticate_frame(socket: WebSocket) -> str | None:
    try:
        async with asyncio.timeout(_AUTH_TIMEOUT):
            frame = await socket.receive()
            if frame["type"] == "websocket.disconnect":
                return None
            raw = frame.get("text")
            if raw is not None and len(raw) <= _MAX_AUTH_FRAME:
                auth = ChatSocketAuth.model_validate_json(raw)
                return hash_token(auth.token.get_secret_value())
    except ValidationError, TimeoutError:
        pass
    await _close(socket, 1008)
    return None


async def serve_chat_socket(socket: WebSocket) -> None:
    if not _origin_allowed(socket):
        await _close(socket, 1008)
        return
    await socket.accept()
    try:
        token_hash = await _authenticate_frame(socket)
        if token_hash is None:
            return

        async def active() -> bool:
            async with asyncio.timeout(_AUTH_TIMEOUT):
                return await chat_session_active(socket, token_hash)

        events: ChatEvents = socket.app.state.chat_events
        with events.subscribe() as listener:
            if not await active():
                await _close(socket, 1008)
                return
            # Reconnect must resync over HTTP even if no live event arrives.
            await asyncio.wait_for(socket.send_json(_CHANGED), _SEND_TIMEOUT)
            await _listen(socket, listener, active)
    except WebSocketDisconnect:
        return
    except (TimeoutError, SQLAlchemyError) as error:
        logger.warning("Chat socket unavailable | error_type={}", type(error).__name__)
        await _close(socket, 1013)


async def _listen(
    socket: WebSocket, listener: ChatSubscription, active: Callable[[], Awaitable[bool]]
) -> None:
    incoming = asyncio.create_task(socket.receive())
    wake = asyncio.create_task(listener.wake.wait())
    try:
        while True:
            done, _ = await asyncio.wait(
                (incoming, wake),
                timeout=_SESSION_CHECK_INTERVAL,
                return_when=asyncio.FIRST_COMPLETED,
            )
            if incoming in done:
                if incoming.result()["type"] != "websocket.disconnect":
                    await _close(socket, 1008)
                return

            changed = listener.take_change()
            if wake.done():
                wake = asyncio.create_task(listener.wake.wait())
            if not await active():
                await _close(socket, 1008)
                return
            if changed:
                await asyncio.wait_for(socket.send_json(_CHANGED), _SEND_TIMEOUT)
    finally:
        for task in (incoming, wake):
            task.cancel()
        await asyncio.gather(incoming, wake, return_exceptions=True)
