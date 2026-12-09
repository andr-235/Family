from pathlib import Path

from fastapi import HTTPException
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.infrastructure.http.headers import PRIVATE_MEDIA, PRIVATE_NO_STORE


async def deliver_video(path: Path, content_type: str) -> FileResponse:
    try:
        stat = await run_in_threadpool(path.stat)
    except FileNotFoundError:
        raise HTTPException(
            404, "Видео не найдено.", headers=PRIVATE_NO_STORE
        ) from None
    return FileResponse(
        path,
        media_type=content_type,
        stat_result=stat,
        headers=PRIVATE_MEDIA,
    )
