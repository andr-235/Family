from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4
from zipfile import ZipFile

from app.api.dependencies import get_auth_service, get_posts_service
from app.infrastructure.photo_storage import PhotoStorage
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.posts import PostsRepository
from app.services.posts import PostsService
from main import app
from tests.http_helpers import png, request


@asynccontextmanager
async def transaction():
    yield


class PhotoZipApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = PhotoStorage(Path(folder.name))
        self.repo = Mock(spec_set=PostsRepository)
        auth = AsyncMock()
        accounts = {
            "owner": SimpleNamespace(id=uuid4()),
            "member": SimpleNamespace(id=uuid4()),
        }
        auth.current_account.side_effect = accounts.get
        service = PostsService(self.repo, self.storage, transaction)
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_posts_service] = lambda: service
        self.addCleanup(app.dependency_overrides.clear)
        self.post_id = uuid4()
        self.url = f"/api/v1/posts/{self.post_id}/photos.zip"

    def add_photos(self, *images: bytes) -> list[PostPhoto]:
        stored = self.storage.save([BytesIO(image) for image in images])
        photos = [
            PostPhoto(
                id=uuid4(),
                storage_key=photo.key,
                position=position,
                content_type=photo.content_type,
                size_bytes=photo.size_bytes,
            )
            for position, photo in enumerate(stored, start=1)
        ]
        self.repo.get_visible.return_value = Post(id=self.post_id, photos=photos)
        return photos

    async def test_both_participants_get_ordered_originals_and_safe_headers(
        self,
    ) -> None:
        originals = (png("blue"), png("red"))
        self.add_photos(*originals)
        for bearer in ("owner", "member"):
            with TemporaryFile("w+b") as output:
                with patch("app.api.posts.TemporaryFile", return_value=output):
                    status, headers, body = await request(
                        app, "GET", self.url, bearer=bearer
                    )
                self.assertTrue(output.closed)
            self.assertEqual(status, 200)
            self.assertEqual(headers[b"content-type"], b"application/zip")
            self.assertEqual(headers[b"cache-control"], b"private, no-store")
            self.assertEqual(headers[b"x-content-type-options"], b"nosniff")
            self.assertEqual(
                headers[b"content-disposition"],
                f'attachment; filename="family-{self.post_id}.zip"'.encode(),
            )
            assert isinstance(body, bytes)
            self.assertEqual(headers[b"content-length"], str(len(body)).encode())
            with ZipFile(BytesIO(body)) as archive:
                names = ["photo-01.png", "photo-02.png"]
                self.assertEqual(archive.namelist(), names)
                self.assertEqual(tuple(archive.read(name) for name in names), originals)

    async def test_requires_session_and_rejects_empty_or_invisible_post(self) -> None:
        self.add_photos(png())
        self.assertEqual((await request(app, "GET", self.url))[0], 401)
        self.repo.get_visible.assert_not_awaited()
        self.add_photos()
        self.assertEqual((await request(app, "GET", self.url, bearer="owner"))[0], 404)
        self.repo.get_visible.return_value = None
        self.assertEqual((await request(app, "GET", self.url, bearer="member"))[0], 404)

    async def test_missing_or_damaged_original_does_not_send_partial_zip(self) -> None:
        photos = self.add_photos(png("blue"), png("red"))
        path = self.storage.path(photos[1].storage_key)
        path.write_bytes(b"corrupt")
        with TemporaryFile("w+b") as output:
            with patch("app.api.posts.TemporaryFile", return_value=output):
                status, headers, _ = await request(
                    app, "GET", self.url, bearer="member"
                )
            self.assertTrue(output.closed)
        self.assertEqual(status, 404)
        self.assertNotIn(b"content-disposition", headers)
        path.unlink()
        self.assertEqual((await request(app, "GET", self.url, bearer="member"))[0], 404)
