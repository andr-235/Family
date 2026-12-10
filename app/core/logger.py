import logging
import sys

from loguru import logger as logger

from app.core.config import LoggingSettings


def _redact_websocket_query(record: logging.LogRecord) -> bool:
    # Uvicorn writes handshake URLs to uvicorn.error, not uvicorn.access.
    args = record.args
    if (
        isinstance(record.msg, str)
        and record.msg.startswith('%s - "WebSocket %s"')
        and isinstance(args, tuple)
        and len(args) >= 2
        and isinstance(args[1], str)
    ):
        record.args = (args[0], args[1].partition("?")[0], *args[2:])
    return True


def configure_logging() -> None:
    logging.getLogger("uvicorn.error").addFilter(_redact_websocket_query)
    settings = LoggingSettings()
    logger.remove()
    logger.add(
        sys.stderr,
        level=settings.level,
        format="{time:YYYY-MM-DD HH:mm:ss.SSS Z} | {level} | {message}",
        backtrace=False,
        diagnose=False,
    )
