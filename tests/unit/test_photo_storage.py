from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from app.infrastructure.photo_storage import (
    MAX_PHOTO_BYTES,
    PhotoStorage,
    PhotoTooLargeError,
)


class PhotoStorageTest(TestCase):
    def test_limit_uses_actual_file_size(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            storage = PhotoStorage(root / "photos")
            with (root / "oversized.jpg").open("w+b") as file:
                file.truncate(MAX_PHOTO_BYTES + 1)
                with self.assertRaises(PhotoTooLargeError):
                    storage.save([file])
            self.assertFalse((root / "photos").exists())
