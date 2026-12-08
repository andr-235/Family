from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from loguru import logger

from app.core.config import AuthSettings, InvitationSettings, MediaSettings
from app.core.db import create_session_factory, open_db_engine
from app.core.logger import configure_logging
from app.infrastructure.photo_storage import PhotoStorage


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging()
    settings = AuthSettings()
    app.state.session_ttl = timedelta(hours=settings.session_ttl_hours)
    app.state.invitation_public_origin = InvitationSettings().public_origin
    app.state.photo_storage = PhotoStorage(MediaSettings().root)
    async with open_db_engine() as engine:
        app.state.session_factory = create_session_factory(engine)
        logger.info(
            "Family API started | session_ttl_hours={}", settings.session_ttl_hours
        )
        yield
    logger.info("Family API stopped")
