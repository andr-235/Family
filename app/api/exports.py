from asyncio import Lock
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import asynccontextmanager
from tempfile import TemporaryFile
from typing import Annotated, BinaryIO
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.dependencies import CurrentAccountDep, DbSessionDep, OwnerAccountDep
from app.api.headers import PRIVATE_NO_STORE
from app.repositories.exports import ExportsRepository
from app.services.exports import (
    MAX_SELECTED_PHOTOS,
    ArchiveLimitError,
    EmptyAlbumError,
    ExportsService,
)


class PhotoSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")

    photo_ids: list[UUID] = Field(min_length=1, max_length=MAX_SELECTED_PHOTOS)

    @field_validator("photo_ids")
    @classmethod
    def unique_photo_ids(cls, photo_ids: list[UUID]) -> list[UUID]:
        if len(set(photo_ids)) != len(photo_ids):
            raise ValueError("Фотографии не должны повторяться.")
        return photo_ids


class ZipResponse(StreamingResponse):
    media_type = "application/zip"


router = APIRouter(prefix="/api/v1", tags=["exports"])
_archive_slot = Lock()
_zip_responses = {
    200: {
        "content": {
            "application/zip": {"schema": {"type": "string", "format": "binary"}}
        }
    },
    404: {"description": "Исходные файлы или альбом недоступны"},
    413: {"description": "Превышен размер или лимит записей или вложений"},
    429: {"description": "Другой архив ещё готовится или скачивается"},
}


async def _get_service(request: Request, session: DbSessionDep) -> ExportsService:
    return ExportsService(
        ExportsRepository(session), request.app.state.photo_storage, session.begin
    )


ExportsServiceDep = Annotated[ExportsService, Depends(_get_service)]


@asynccontextmanager
async def _open_zip(
    write_zip: Callable[[BinaryIO], Awaitable[int]],
) -> AsyncIterator[tuple[BinaryIO, int]]:
    if _archive_slot.locked():
        raise HTTPException(
            429, "Другой архив ещё загружается.", headers=PRIVATE_NO_STORE
        )
    async with _archive_slot:
        with TemporaryFile("w+b") as output:
            try:
                size = await write_zip(output)
            except EmptyAlbumError:
                raise HTTPException(
                    404, "В альбоме пока нет фотографий.", headers=PRIVATE_NO_STORE
                ) from None
            except FileNotFoundError:
                raise HTTPException(
                    404, "Один из исходных файлов недоступен.", headers=PRIVATE_NO_STORE
                ) from None
            except ArchiveLimitError:
                raise HTTPException(
                    413,
                    "Слишком много записей или файлов для одного ZIP.",
                    headers=PRIVATE_NO_STORE,
                ) from None
            except OSError:
                raise HTTPException(
                    503, "Не удалось подготовить ZIP.", headers=PRIVATE_NO_STORE
                ) from None
            yield output, size


async def _open_album_zip(
    album_id: UUID, _account: CurrentAccountDep, service: ExportsServiceDep
) -> AsyncIterator[tuple[BinaryIO, int]]:
    async with _open_zip(lambda output: service.album_zip(album_id, output)) as archive:
        yield archive


async def _open_family_zip(
    _account: OwnerAccountDep, service: ExportsServiceDep
) -> AsyncIterator[tuple[BinaryIO, int]]:
    async with _open_zip(service.family_zip) as archive:
        yield archive


@router.get(
    "/albums/{album_id}/photos.zip",
    response_class=ZipResponse,
    responses=_zip_responses,
)
async def album_zip(
    album_id: UUID,
    archive: Annotated[tuple[BinaryIO, int], Depends(_open_album_zip, scope="request")],
) -> ZipResponse:
    return _download(archive, f"family-album-{album_id}.zip")


async def _open_selected_zip(
    selection: PhotoSelection, _account: CurrentAccountDep, service: ExportsServiceDep
) -> AsyncIterator[tuple[BinaryIO, int]]:
    async with _open_zip(
        lambda output: service.selected_zip(selection.photo_ids, output)
    ) as archive:
        yield archive


@router.post(
    "/photo-archive/selection.zip",
    response_class=ZipResponse,
    responses=_zip_responses,
    max_body_size=4 * 1024,
)
async def selected_zip(
    archive: Annotated[
        tuple[BinaryIO, int], Depends(_open_selected_zip, scope="request")
    ],
) -> ZipResponse:
    return _download(archive, "family-selected-photos.zip")


@router.get("/export.zip", response_class=ZipResponse, responses=_zip_responses)
async def family_zip(
    archive: Annotated[
        tuple[BinaryIO, int], Depends(_open_family_zip, scope="request")
    ],
) -> ZipResponse:
    return _download(archive, "family-export.zip")


def _chunks(file: BinaryIO) -> Iterator[bytes]:
    while chunk := file.read(64 * 1024):
        yield chunk


def _download(archive: tuple[BinaryIO, int], filename: str) -> ZipResponse:
    output, size = archive
    return ZipResponse(
        _chunks(output),
        headers={
            **PRIVATE_NO_STORE,
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(size),
            "X-Content-Type-Options": "nosniff",
        },
    )
