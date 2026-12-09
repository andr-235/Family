from pathlib import Path
from zipfile import ZipFile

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
