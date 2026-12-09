import sys

from loguru import logger as logger

from app.core.config import LoggingSettings


def configure_logging() -> None:
    settings = LoggingSettings()
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.level,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS Z} | {level} | {message}",
        backtrace=False,
        diagnose=False,
    )
