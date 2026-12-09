from pathlib import Path
from typing import BinaryIO
from zipfile import ZIP_STORED, ZipFile

from app.infrastructure.photos.storage import MAX_PHOTO_BYTES
from app.infrastructure.zip_io import copy_original, original_extension


def write_photo_zip(
    output: BinaryIO, photos: list[tuple[Path, str, int]], *, digits: int = 2
) -> int:
    # JPEG, PNG and WebP are already compressed.
    with ZipFile(output, mode="w", compression=ZIP_STORED) as archive:
        for index, (path, content_type, size) in enumerate(photos, start=1):
            extension = original_extension(content_type)
            if extension is None or not 1 <= size <= MAX_PHOTO_BYTES:
                raise FileNotFoundError
            copy_original(archive, f"photo-{index:0{digits}d}.{extension}", path, size)
    size = output.tell()
    output.seek(0)
    return size
