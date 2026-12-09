from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException, Response
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.infrastructure.http.file_responses import file_chunks
from app.infrastructure.http.headers import PRIVATE_MEDIA, PRIVATE_NO_STORE
from app.infrastructure.photos.preview import render_jpeg
from app.infrastructure.photos.storage import InvalidPhotoError
from app.schemas.photos import PhotoVariant


async def photo_original(path: Path, content_type: str) -> StreamingResponse:
    try:
        file = await run_in_threadpool(path.open, "rb")
    except FileNotFoundError:
        raise HTTPException(404, "Фото не найдено.", headers=PRIVATE_NO_STORE) from None
    return StreamingResponse(
        _photo_chunks(file),
        media_type=content_type,
        headers=PRIVATE_MEDIA,
        background=BackgroundTask(file.close),
    )


async def photo_jpeg(path: Path, max_edge: int) -> Response:
    try:
        preview = await run_in_threadpool(render_jpeg, path, max_edge)
    except FileNotFoundError, InvalidPhotoError:
        raise HTTPException(404, "Фото не найдено.", headers=PRIVATE_NO_STORE) from None
    return Response(preview, media_type="image/jpeg", headers=PRIVATE_MEDIA)


def _photo_chunks(file: BinaryIO) -> Iterator[bytes]:
    with file:
        yield from file_chunks(file)


async def deliver_photo(
    path: Path, content_type: str, variant: PhotoVariant
) -> Response:
    if variant == "original":
        return await photo_original(path, content_type)
    return await photo_jpeg(path, 800 if variant == "preview" else 2400)
