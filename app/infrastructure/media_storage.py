from pathlib import Path
from shutil import copyfileobj
from typing import BinaryIO
from uuid import UUID

from app.core.logger import logger


class MediaStorage:
    def __init__(self, root: Path) -> None:
        self.root = root

    def path(self, key: UUID) -> Path:
        return self.root / key.hex

    def open(self, key: UUID) -> BinaryIO:
        return self.path(key).open("rb")

    def save(self, key: UUID, file: BinaryIO) -> None:
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        target = self.path(key).open("xb")
        try:
            with target:
                copyfileobj(file, target)
        except Exception:
            self.remove([key])
            raise

    def remove(self, keys: list[UUID]) -> bool:
        success = True
        for key in keys:
            try:
                self.path(key).unlink(missing_ok=True)
            except OSError:
                success = False
                logger.warning("Media file cleanup failed | storage_key={}", key)
        return success
