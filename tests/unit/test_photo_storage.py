from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from uuid import uuid4

from app.infrastructure.media_storage import MediaStorage
from app.infrastructure.photos.storage import (
    MAX_PHOTO_BYTES,
    PhotoTooLargeError,
    photo_fingerprints,
    save_photo,
)
from tests.http_helpers import png


class MediaStorageTest(TestCase):
    def test_existing_file_is_not_overwritten_or_removed(self) -> None:
        with TemporaryDirectory() as folder:
            storage = MediaStorage(Path(folder))
            key = uuid4()
            storage.save(key, BytesIO(b"original"))
            self.assertEqual(storage.path(key), Path(folder) / key.hex)
            with self.assertRaises(FileExistsError):
                storage.save(key, BytesIO(b"new"))
            with storage.open(key) as file:
                self.assertEqual(file.read(), b"original")
            self.assertTrue(storage.remove([key]))
            self.assertTrue(storage.remove([key]))


class PhotoStorageTest(TestCase):
    def test_digest_matches_original_and_old_files(self) -> None:
        data = png("blue")
        with TemporaryDirectory() as folder:
            storage = MediaStorage(Path(folder))
            first, same, other = (
                save_photo(storage, BytesIO(image))
                for image in (data, data, png("red"))
            )
            self.assertNotEqual(first.key, same.key)
            self.assertEqual(first.sha256, sha256(data).hexdigest())
            self.assertEqual(first.sha256, same.sha256)
            self.assertNotEqual(first.sha256, other.sha256)
            self.assertEqual(storage.path(first.key).read_bytes(), data)
            self.assertEqual(
                photo_fingerprints(storage, {first.key: same.key}),
                {first.key: first.sha256},
            )

    def test_heif_original_and_safe_display(self) -> None:
        from PIL import Image

        from app.infrastructure.photos.preview import render_jpeg

        with TemporaryDirectory() as folder, BytesIO() as raw:
            with Image.new("RGB", (72, 36), "blue") as image:
                image.save(raw, format="HEIF")
            original = raw.getvalue()
            storage = MediaStorage(Path(folder))
            saved = save_photo(storage, raw)
            path = storage.path(saved.key)
            self.assertIn(saved.content_type, ("image/heif", "image/heic"))
            self.assertEqual(path.read_bytes(), original)
            with Image.open(BytesIO(render_jpeg(path))) as display:
                self.assertEqual(display.format, "JPEG")
                self.assertEqual(display.size, (72, 36))

    def test_limit_uses_actual_file_size(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            storage = MediaStorage(root / "photos")
            with (root / "oversized.jpg").open("w+b") as file:
                file.truncate(MAX_PHOTO_BYTES + 1)
                with self.assertRaises(PhotoTooLargeError):
                    save_photo(storage, file)
            self.assertFalse((root / "photos").exists())
