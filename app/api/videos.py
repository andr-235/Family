from uuid import UUID

from fastapi import APIRouter, Response, UploadFile
from fastapi.responses import FileResponse

from app.infrastructure.http.dependencies import CurrentAccountDep, VideosServiceDep
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.infrastructure.http.video_responses import deliver_video
from app.infrastructure.video_storage import (
    MAX_VIDEO_BYTES,
    MAX_VIDEO_DURATION_MS,
    VIDEO_TYPES,
)
from app.schemas.videos import VideoUploadResponse

router = APIRouter(prefix="/videos", tags=["videos"])

VIDEO_CONTENT = {
    mime: {"schema": {"type": "string", "format": "binary"}} for mime in VIDEO_TYPES
}


@router.post(
    "",
    status_code=201,
    max_body_size=MAX_VIDEO_BYTES + 64 * 1024,
    responses={
        201: {"description": "Видео загружено и ожидает прикрепления"},
        401: SESSION_REQUIRED,
        413: {"description": "Файл или запрос превышает допустимый размер"},
        415: {"description": "Неподдерживаемое или повреждённое видео"},
        422: {
            "description": (
                "Некорректные данные или длительность видео превышает "
                f"{MAX_VIDEO_DURATION_MS / 1000:g} секунд"
            )
        },
        429: {"description": "Достигнут лимит неприкреплённых видео"},
        503: {"description": "Проверка видео временно недоступна"},
    },
)
async def upload_video(
    file: UploadFile,
    account: CurrentAccountDep,
    service: VideosServiceDep,
) -> VideoUploadResponse:
    video = await service.upload(account.id, file.file)
    return VideoUploadResponse(video_id=video.id, expires_at=video.expires_at)


@router.delete(
    "/uploads/{video_id}",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Неприкреплённая загрузка отменена"},
        401: SESSION_REQUIRED,
    },
)
async def cancel_video_upload(
    video_id: UUID, account: CurrentAccountDep, service: VideosServiceDep
) -> None:
    await service.cancel_upload(account.id, video_id)


@router.get(
    "/{video_id}",
    response_class=FileResponse,
    responses={
        200: {
            "description": "Видео в исходном формате",
            "content": VIDEO_CONTENT,
        },
        206: {
            "description": "Один или несколько диапазонов файла",
            "content": {
                **VIDEO_CONTENT,
                "multipart/byteranges": {
                    "schema": {"type": "string", "format": "binary"}
                },
            },
        },
        404: {"description": "Видео не найдено"},
        416: {"description": "Некорректный диапазон"},
        401: SESSION_REQUIRED,
    },
)
async def get_video(
    video_id: UUID, account: CurrentAccountDep, service: VideosServiceDep
) -> FileResponse:
    path, content_type = await service.original(account.id, video_id)
    return await deliver_video(path, content_type)
