from collections.abc import Awaitable, Callable
from time import perf_counter
from types import FunctionType

from fastapi import Request, Response

from app.core.logger import logger
from app.infrastructure.http.headers import PRIVATE_NO_STORE

API_V1_PREFIX = "/api/v1"


def _below_api_v1(path: str) -> bool:
    return path == API_V1_PREFIX or path.startswith(f"{API_V1_PREFIX}/")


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
        template = getattr(route, "path_format", None)
        if template is None:
            template = "<unmatched>"
        elif _below_api_v1(request.url.path) and not _below_api_v1(template):
            # FastAPI exposes the leaf template without the parent router prefix.
            template = f"{API_V1_PREFIX}{template}"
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
            "{} {} -> {} | response_start={:.2f} ms | {}{}",
            request.method,
            template,
            status,
            duration_ms,
            source,
            error_suffix,
        )


async def apply_api_cache_policy(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    response = await call_next(request)
    path = request.url.path
    if (
        request.method == "POST"
        and path == f"{API_V1_PREFIX}/invitations"
        and response.status_code == 201
    ):
        response.headers["Cache-Control"] = "no-store"
    elif _below_api_v1(path) and "cache-control" not in response.headers:
        response.headers.update(PRIVATE_NO_STORE)
    return response
