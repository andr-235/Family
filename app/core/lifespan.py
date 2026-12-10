import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, nullcontext, suppress
from datetime import timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.engine import Connection

from app.core.config import (
    AuthSettings,
    InvitationSettings,
    MaintenanceSettings,
    MediaSettings,
    PushSettings,
    RedisSettings,
)
from app.core.db import create_session_factory, open_db_engine
from app.core.logger import configure_logging, logger
from app.core.maintenance import run_media_cleanup
from app.infrastructure.login_limiter import LoginLimiter
from app.infrastructure.media_storage import MediaStorage
from app.infrastructure.web_push import WebPushSender
from app.services.chat_push import ChatPushService


def _upgrade_database(connection: Connection) -> None:
    config = Config(
        toml_file=Path(__file__).resolve().parents[2] / "pyproject.toml",
        attributes={"connection": connection},
    )
    command.upgrade(config, "head")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging()
    settings = AuthSettings()
    app.state.session_ttl = timedelta(hours=settings.session_ttl_hours)
    app.state.invitation_public_origin = InvitationSettings().public_origin
    storage = MediaStorage(MediaSettings().root)
    app.state.media_storage = storage
    redis = RedisSettings()
    maintenance = MaintenanceSettings()
    client = (
        Redis.from_url(
            redis.url.get_secret_value(),
            socket_connect_timeout=redis.timeout_seconds,
            socket_timeout=redis.timeout_seconds,
        )
        if redis.url is not None
        else None
    )
    app.state.login_limiter = (
        LoginLimiter(client, redis.login_max_failures, redis.login_window_seconds)
        if client is not None
        else None
    )

    redis_context = client if client is not None else nullcontext()
    async with open_db_engine() as engine, redis_context:
        async with engine.begin() as connection:
            await connection.run_sync(_upgrade_database)

        factory = create_session_factory(engine)
        app.state.session_factory = factory
        push = PushSettings()
        app.state.chat_push = (
            ChatPushService(factory, WebPushSender(push), push.public_key)
            if push.public_key and push.private_key and push.subject
            else None
        )
        logger.info(
            "Family API started | session_ttl_hours={}", settings.session_ttl_hours
        )
        cleanup = asyncio.create_task(
            run_media_cleanup(factory, storage, maintenance.cleanup_interval_seconds)
        )
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
    logger.info("Family API stopped")
