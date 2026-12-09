from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from app.infrastructure.photo_storage import (
    MAX_PHOTO_BYTES,
    PhotoStorage,
    PhotoTooLargeError,
)
from tests.http_helpers import png


class PhotoStorageTest(TestCase):
    def test_digest_matches_original_and_old_files(self) -> None:
        data = png("blue")
        with TemporaryDirectory() as folder:
            storage = PhotoStorage(Path(folder))
            first, same, other = storage.save(
                [BytesIO(data), BytesIO(data), BytesIO(png("red"))]
            )
            self.assertNotEqual(first.key, same.key)
            self.assertEqual(first.sha256, sha256(data).hexdigest())
            self.assertEqual(first.sha256, same.sha256)
            self.assertNotEqual(first.sha256, other.sha256)
            self.assertEqual(storage.path(first.key).read_bytes(), data)
            self.assertEqual(
                storage.fingerprints({first.key: same.key}), {first.key: first.sha256}
            )

    def test_heif_original_and_safe_display(self) -> None:
        from PIL import Image

        from app.infrastructure.photo_preview import render_jpeg

        with TemporaryDirectory() as folder, BytesIO() as raw:
            with Image.new("RGB", (72, 36), "blue") as image:
                image.save(raw, format="HEIF")
            original = raw.getvalue()
            storage = PhotoStorage(Path(folder))
            (saved,) = storage.save([raw])
            path = storage.path(saved.key)
            self.assertIn(saved.content_type, ("image/heif", "image/heic"))
            self.assertEqual(path.read_bytes(), original)
            with Image.open(BytesIO(render_jpeg(path))) as display:
                self.assertEqual(display.format, "JPEG")
                self.assertEqual(display.size, (72, 36))

    def test_limit_uses_actual_file_size(self) -> None:
        with TemporaryDirectory() as folder:
            root = Path(folder)
            storage = PhotoStorage(root / "photos")
            with (root / "oversized.jpg").open("w+b") as file:
                file.truncate(MAX_PHOTO_BYTES + 1)
                with self.assertRaises(PhotoTooLargeError):
                    storage.save([file])
            self.assertFalse((root / "photos").exists())
