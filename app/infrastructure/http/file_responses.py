from asyncio import Lock
from collections.abc import AsyncIterator, Awaitable, Callable, Generator, Iterator
from contextlib import ExitStack, asynccontextmanager, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import BinaryIO

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

from app.infrastructure.http.headers import PRIVATE_MEDIA, PRIVATE_NO_STORE
from app.services.errors import ArchiveLimitError, EmptyAlbumError

_archive_slot = Lock()
ZIP_RESPONSES = {
    200: {
        "description": "ZIP-архив готов к скачиванию",
        "content": {
            "application/zip": {"schema": {"type": "string", "format": "binary"}}
        },
    },
    404: {"description": "Запись, альбом или исходные файлы недоступны"},
    413: {"description": "Превышен размер запроса, архива или лимит файлов"},
    429: {"description": "Другой архив ещё готовится или скачивается"},
    503: {"description": "Не удалось подготовить ZIP"},
}


class ZipResponse(StreamingResponse):
    media_type = "application/zip"


@contextmanager
def temporary_zip_file() -> Generator[BinaryIO, None, None]:
    with TemporaryDirectory() as directory:
        with (Path(directory) / "archive.zip").open("w+b") as output:
            yield output


def file_chunks(file: BinaryIO) -> Iterator[bytes]:
    while chunk := file.read(64 * 1024):
        yield chunk


def zip_download(archive: tuple[BinaryIO, int], filename: str) -> ZipResponse:
    file, size = archive
    return ZipResponse(
        file_chunks(file),
        headers={
            **PRIVATE_MEDIA,
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Length": str(size),
        },
    )


@asynccontextmanager
async def open_zip(
    write_zip: Callable[[BinaryIO], Awaitable[int]], filename: str
) -> AsyncIterator[ZipResponse]:
    if _archive_slot.locked():
        raise HTTPException(
            429, "Другой архив ещё загружается.", headers=PRIVATE_NO_STORE
        )
    async with _archive_slot:
        with ExitStack() as stack:
            try:
                output = stack.enter_context(temporary_zip_file())
            except OSError:
                raise HTTPException(
                    503, "Не удалось подготовить ZIP.", headers=PRIVATE_NO_STORE
                ) from None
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
            yield zip_download((output, size), filename)
