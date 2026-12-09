from pathlib import Path
from typing import BinaryIO
from zipfile import ZIP_STORED, ZipFile

from app.infrastructure.photo_storage import MAX_PHOTO_BYTES

_extensions = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/heif": "heif",
    "image/heic": "heic",
}


def original_extension(content_type: str) -> str | None:
    return _extensions.get(content_type)


def copy_original(archive: ZipFile, name: str, path: Path, size: int) -> None:
    with path.open("rb") as source, archive.open(name, mode="w") as entry:
        remaining = size
        while remaining:
            data = source.read(min(remaining, 64 * 1024))
            if not data:
                raise FileNotFoundError
            entry.write(data)
            remaining -= len(data)
        if source.read(1):
            raise FileNotFoundError


def write_photo_zip(output: BinaryIO, photos: list[tuple[Path, str, int]]) -> int:
    # JPEG, PNG and WebP are already compressed.
    with ZipFile(output, mode="w", compression=ZIP_STORED) as archive:
        for index, (path, content_type, size) in enumerate(photos, start=1):
            extension = original_extension(content_type)
            if extension is None or not 1 <= size <= MAX_PHOTO_BYTES:
                raise FileNotFoundError
            copy_original(archive, f"photo-{index:02d}.{extension}", path, size)
    size = output.tell()
    output.seek(0)
    return size
