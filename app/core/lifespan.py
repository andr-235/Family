import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from datetime import timedelta

from fastapi import FastAPI
from loguru import logger

from app.core.config import AuthSettings, InvitationSettings, MediaSettings
from app.core.db import create_session_factory, open_db_engine
from app.core.logger import configure_logging
from app.core.maintenance import purge_posts_periodically
from app.infrastructure.photo_storage import PhotoStorage


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging()
    settings = AuthSettings()
    app.state.session_ttl = timedelta(hours=settings.session_ttl_hours)
    app.state.invitation_public_origin = InvitationSettings().public_origin
    storage = PhotoStorage(MediaSettings().root)
    app.state.photo_storage = storage
    async with open_db_engine() as engine:
        factory = create_session_factory(engine)
        app.state.session_factory = factory
        logger.info(
            "Family API started | session_ttl_hours={}", settings.session_ttl_hours
        )
        cleanup = asyncio.create_task(purge_posts_periodically(factory, storage))
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError):
                await cleanup
    logger.info("Family API stopped")
