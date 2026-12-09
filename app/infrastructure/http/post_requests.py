from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as StarletteHTTPException


class PostPayloadRoute(APIRoute):
    """Preserve post-specific HTTP errors while FastAPI parses the body."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        handle = super().get_route_handler()
        if not self.methods.intersection({"POST", "PATCH"}):
            return handle

        async def json_only(request: Request) -> Response:
            media_type = request.headers.get("content-type", "").split(";", 1)[0]
            if media_type.strip().lower() != "application/json":
                raise HTTPException(415, "Ожидается application/json.")
            try:
                return await handle(request)
            except RequestValidationError as exc:
                errors = exc.errors()
                if all(error["loc"] and error["loc"][0] == "body" for error in errors):
                    detail = "Некорректный JSON публикации."
                    if len(errors) == 1 and errors[0]["type"] == "post_attachments":
                        detail = errors[0]["msg"]
                    raise HTTPException(422, detail) from None
                raise
            except StarletteHTTPException as exc:
                if exc.status_code == 400 and isinstance(exc.__cause__, UnicodeError):
                    raise HTTPException(422, "Некорректный JSON публикации.") from None
                raise

        return json_only
