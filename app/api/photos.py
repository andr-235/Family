from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Response

from app.infrastructure.http.dependencies import (
    CurrentAccountDep,
    PhotosServiceDep,
    PhotoZipDep,
    get_current_account,
)
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.infrastructure.http.file_responses import ZIP_RESPONSES, ZipResponse
from app.infrastructure.http.photo_responses import deliver_photo
from app.infrastructure.photos.storage import IMAGE_TYPES, MAX_PHOTO_BYTES
from app.schemas.photos import (
    PhotoArchiveQuery,
    PhotoQuery,
    PhotoUploadForm,
    PhotoUploadResponse,
)
from app.schemas.posts import FeedResponse

router = APIRouter(tags=["photos"])


@router.post(
    "/photos",
    status_code=201,
    max_body_size=MAX_PHOTO_BYTES + 64 * 1024,
    responses={
        201: {"description": "Фото загружено и ожидает прикрепления"},
        401: SESSION_REQUIRED,
        413: {"description": "Файл или запрос превышает допустимый размер"},
        415: {"description": "Неподдерживаемое или повреждённое изображение"},
        429: {"description": "Достигнут лимит неприкреплённых фото"},
    },
)
async def upload_photo(
    form: Annotated[PhotoUploadForm, File()],
    account: CurrentAccountDep,
    service: PhotosServiceDep,
) -> PhotoUploadResponse:
    photo = await service.upload(account.id, form.file.file)
    return PhotoUploadResponse(photo_id=photo.id, expires_at=photo.expires_at)


@router.delete(
    "/photos/uploads/{photo_id}",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Неприкреплённая загрузка отменена"},
        401: SESSION_REQUIRED,
    },
)
async def cancel_photo_upload(
    photo_id: UUID, account: CurrentAccountDep, service: PhotosServiceDep
) -> None:
    await service.cancel_upload(account.id, photo_id)


@router.post(
    "/photos/zip",
    dependencies=[Depends(get_current_account)],
    response_class=ZipResponse,
    max_body_size=4 * 1024,
    responses={**ZIP_RESPONSES, 401: SESSION_REQUIRED},
)
async def download_photo_zip(archive: PhotoZipDep) -> ZipResponse:
    return archive


@router.get(
    "/photos/{photo_id}",
    response_class=Response,
    responses={
        200: {
            "description": "Оригинал фото или JPEG выбранного размера",
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in sorted({*IMAGE_TYPES.values(), "image/heic"})
            },
        },
        401: SESSION_REQUIRED,
        404: {"description": "Фото не найдено или недоступно"},
    },
)
async def get_photo(
    photo_id: UUID,
    account: CurrentAccountDep,
    service: PhotosServiceDep,
    query: Annotated[PhotoQuery, Query()],
) -> Response:
    path, content_type = await service.original(account.id, photo_id)
    return await deliver_photo(path, content_type, query.variant)


@router.get(
    "/photo-archive",
    response_model_exclude_unset=True,
    responses={
        200: {"description": "Страница фотоархива"},
        401: SESSION_REQUIRED,
    },
)
async def list_photo_archive(
    account: CurrentAccountDep,
    service: PhotosServiceDep,
    query: Annotated[PhotoArchiveQuery, Query()],
) -> FeedResponse:
    page = await service.archive_page(
        account.id, query.limit, query.offset, month=query.month
    )
    return FeedResponse.model_validate(page)
