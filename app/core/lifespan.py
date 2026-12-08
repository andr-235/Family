from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import timedelta

from fastapi import FastAPI
from loguru import logger

from app.core.config import AuthSettings
from app.core.db import create_db_engine, create_session_factory
from app.core.logger import configure_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging()
    settings = AuthSettings()
    app.state.session_ttl = timedelta(hours=settings.session_ttl_hours)
    engine = create_db_engine()
    try:
        app.state.session_factory = create_session_factory(engine)
        logger.info(
            "Family API started | session_ttl_hours={}", settings.session_ttl_hours
        )
        yield
    finally:
        await engine.dispose()
        logger.info("Family API stopped")
