import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from datetime import timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from loguru import logger
from sqlalchemy.engine import Connection

from app.core.config import AuthSettings, InvitationSettings, MediaSettings
from app.core.db import create_session_factory, open_db_engine
from app.core.logger import configure_logging
from app.core.maintenance import purge_posts_periodically
from app.infrastructure.photo_storage import PhotoStorage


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
    storage = PhotoStorage(MediaSettings().root)
    app.state.photo_storage = storage
    async with open_db_engine() as engine:
        async with engine.begin() as connection:
            await connection.run_sync(_upgrade_database)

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
