from collections.abc import Awaitable, Callable
from time import perf_counter
from types import FunctionType

from fastapi import Request, Response
from loguru import logger


async def log_request(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    started = perf_counter()
    status = 500
    error_suffix = ""
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    except Exception as exc:
        error_suffix = f" | error_type={type(exc).__name__}"
        raise
    finally:
        duration_ms = (perf_counter() - started) * 1000
        route = request.scope.get("route")
        # A raw path can contain invitation tokens; log the route template only.
        template = getattr(route, "path_format", "<unmatched>")
        endpoint = request.scope.get("endpoint")
        source = "-"
        if isinstance(endpoint, FunctionType) and endpoint.__module__.startswith(
            "app."
        ):
            module = endpoint.__module__.replace(".", "/")
            source = f"{module}.py:{endpoint.__code__.co_firstlineno}"

        level = "ERROR" if status >= 500 else "WARNING" if status >= 400 else "INFO"
        logger.log(
            level,
            "{} {} -> {} | {:.2f} ms | {}{}",
            request.method,
            template,
            status,
            duration_ms,
            source,
            error_suffix,
        )
