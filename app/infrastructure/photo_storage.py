from dataclasses import dataclass
from os import SEEK_END
from pathlib import Path
from shutil import copyfileobj
from struct import error as StructError
from typing import BinaryIO
from uuid import UUID, uuid4

from loguru import logger
from PIL import Image

MAX_PHOTO_BYTES = 20_000_000
IMAGE_TYPES = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}


class PhotoTooLargeError(Exception):
    pass


class InvalidPhotoError(Exception):
    pass


@dataclass(frozen=True)
class StoredPhoto:
    key: UUID
    content_type: str
    size_bytes: int


class PhotoStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path(self, key: UUID) -> Path:
        return self.root / key.hex

    def save(self, files: list[BinaryIO]) -> list[StoredPhoto]:
        stored = []
        try:
            for file in files:
                stored.append(self._save_one(file))
        except Exception:
            self.remove([photo.key for photo in stored])
            raise
        return stored

    def _save_one(self, file: BinaryIO) -> StoredPhoto:
        size = file.seek(0, SEEK_END)
        if size > MAX_PHOTO_BYTES:
            raise PhotoTooLargeError
        file.seek(0)
        try:
            with Image.open(file, formats=list(IMAGE_TYPES)) as image:
                if image.width * image.height > 50_000_000 or getattr(
                    image, "is_animated", False
                ):
                    raise InvalidPhotoError
                format_name = image.format
                image.verify()
            with Image.open(file, formats=list(IMAGE_TYPES)) as image:
                image.load()
        except (
            OSError,
            ValueError,
            SyntaxError,
            StructError,
            Image.DecompressionBombError,
        ):
            raise InvalidPhotoError from None
        if format_name not in IMAGE_TYPES:
            raise InvalidPhotoError

        key = uuid4()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        file.seek(0)
        target = self.path(key).open("xb")
        try:
            with target:
                copyfileobj(file, target)
        except OSError:
            self.remove([key])
            raise
        return StoredPhoto(key, IMAGE_TYPES[format_name], size)

    def remove(self, keys: list[UUID]) -> bool:
        success = True
        for key in keys:
            try:
                self.path(key).unlink(missing_ok=True)
            except OSError:
                success = False
                logger.warning("Photo cleanup failed | storage_key={}", key)
        return success
