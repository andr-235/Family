from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from PIL import Image

from app.api.dependencies import get_auth_service, get_posts_service
from app.infrastructure.photo_preview import render_jpeg
from app.infrastructure.photo_storage import InvalidPhotoError
from app.services.errors import PostNotFoundError
from main import app
from tests.http_helpers import request


class PhotoPreviewTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.post_id, self.photo_id = uuid4(), uuid4()
        self.url = f"/api/v1/posts/{self.post_id}/photos/{self.photo_id}"
        self.auth = AsyncMock()
        self.auth.current_account.return_value = SimpleNamespace(id=uuid4())
        self.posts = AsyncMock()
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_posts_service] = lambda: self.posts
        self.addCleanup(app.dependency_overrides.clear)

    def test_scales_and_orients_without_exif(self) -> None:
        source = self.folder / "rotated.jpg"
        with Image.new("RGB", (1600, 900), "blue") as photo:
            exif = photo.getexif()
            exif[274] = 6
            exif[270] = "private caption"
            photo.save(source, exif=exif)

        original = source.read_bytes()
        with Image.open(BytesIO(render_jpeg(source))) as preview:
            self.assertEqual(preview.size, (450, 800))
            self.assertEqual(preview.format, "JPEG")
            self.assertFalse(preview.getexif())
        self.assertEqual(source.read_bytes(), original)

    def test_preview_handles_alpha_without_upscaling(self) -> None:
        source = self.folder / "transparent.png"
        with Image.new("RGBA", (11, 5), (0, 0, 0, 0)) as photo:
            photo.save(source)
        with Image.open(BytesIO(render_jpeg(source))) as preview:
            self.assertEqual(preview.size, (11, 5))
            self.assertEqual(preview.mode, "RGB")
            self.assertGreater(min(preview.tobytes()), 230)

    def test_rejects_unreadable_input(self) -> None:
        source = self.folder / "bad-photo"
        source.write_bytes(b"not an image")
        with self.assertRaises(InvalidPhotoError):
            render_jpeg(source)

    async def test_preview_access_mime_and_original_bytes(self) -> None:
        source = self.folder / "photo.png"
        with Image.new("RGB", (1400, 1000), "blue") as photo:
            photo.save(source)
        self.posts.photo.return_value = source, "image/png"

        status, _, _ = await request(app, "GET", f"{self.url}/preview")
        self.assertEqual(status, 401)
        self.posts.photo.assert_not_awaited()

        status, headers, body = await request(
            app, "GET", f"{self.url}/preview", bearer="session"
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"content-type"], b"image/jpeg")
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(headers[b"x-content-type-options"], b"nosniff")
        self.posts.photo.assert_awaited_once_with(self.post_id, self.photo_id)
        with Image.open(BytesIO(body)) as preview:
            self.assertEqual(preview.size, (800, 571))

        status, headers, body = await request(app, "GET", self.url, bearer="session")
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"content-type"], b"image/png")
        self.assertEqual(body, source.read_bytes())

    async def test_preview_of_hidden_or_missing_photo_is_not_found(self) -> None:
        self.posts.photo.side_effect = PostNotFoundError
        status, headers, _ = await request(
            app, "GET", f"{self.url}/preview", bearer="session"
        )
        self.assertEqual(status, 404)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")

        self.posts.photo.side_effect = None
        self.posts.photo.return_value = self.folder / "missing", "image/png"
        status, headers, _ = await request(
            app, "GET", f"{self.url}/preview", bearer="session"
        )
        self.assertEqual(status, 404)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
