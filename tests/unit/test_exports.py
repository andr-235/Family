from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from io import BytesIO
from json import loads
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zipfile import ZipFile

from app.api.dependencies import get_auth_service
from app.api.exports import _get_service
from app.infrastructure.photo_storage import PhotoStorage
from app.services.exports import MAX_ALBUM_PHOTOS, ExportsService
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def _transaction():
    yield


class ExportsTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.storage = PhotoStorage(self.folder)
        self.album = SimpleNamespace(id=uuid4(), name="../Семейный альбом")
        self.photo = SimpleNamespace(
            id=uuid4(),
            position=1,
            content_type="image/heic",
            storage_key=uuid4(),
            size_bytes=14,
        )
        self.original = b"original-photo"
        self.storage.path(self.photo.storage_key).write_bytes(self.original)
        self.video_key = uuid4()
        self.video = b"original-video"
        self.storage.path(self.video_key).write_bytes(self.video)
        self.post = SimpleNamespace(
            id=uuid4(),
            author_id=uuid4(),
            text="Запись за июль",
            event_date=date(2026, 7, 12),
            created_at=datetime(2026, 7, 13, tzinfo=UTC),
            updated_at=None,
            photos=[self.photo],
            video_key=self.video_key,
            video_content_type="video/mp4",
            video_size_bytes=len(self.video),
            video_duration_ms=900,
        )
        self.repo = AsyncMock()
        self.repo.album_exists.return_value = True
        self.repo.album_photos.return_value = [self.photo]
        self.repo.visible_text_bytes.return_value = len(self.post.text.encode())
        self.repo.visible_posts.return_value = [(self.post, self.album)]
        self.service = ExportsService(self.repo, self.storage, _transaction)
        self.auth = AsyncMock()
        self.auth.current_account.side_effect = lambda bearer: (
            SimpleNamespace(id=uuid4(), role=bearer)
            if bearer in {"owner", "member"}
            else None
        )
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[_get_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)
        self.album_url = f"/api/v1/albums/{self.album.id}/photos.zip"

    async def test_album_zip_for_both_roles_contains_exact_originals(self) -> None:
        for role in ("owner", "member"):
            with self.subTest(role=role):
                status, headers, body = await request(
                    app, "GET", self.album_url, bearer=role
                )
                self.assertEqual(status, 200)
                self.assertEqual(headers[b"content-type"], b"application/zip")
                self.assertEqual(headers[b"cache-control"], b"private, no-store")
                self.assertEqual(int(headers[b"content-length"]), len(body))
                expected = f'attachment; filename="family-album-{self.album.id}.zip"'
                self.assertEqual(headers[b"content-disposition"], expected.encode())
                with ZipFile(BytesIO(body)) as archive:
                    self.assertEqual(archive.namelist(), ["photo-001.heic"])
                    self.assertEqual(archive.read("photo-001.heic"), self.original)
        self.repo.visible_posts.assert_not_awaited()

    async def test_family_zip_is_owner_only_and_has_an_explicit_manifest(self) -> None:
        status, _, _ = await request(app, "GET", "/api/v1/export.zip")
        self.assertEqual(status, 401)
        status, _, _ = await request(app, "GET", "/api/v1/export.zip", bearer="member")
        self.assertEqual(status, 403)
        self.repo.visible_posts.assert_not_awaited()

        status, headers, body = await request(
            app, "GET", "/api/v1/export.zip", bearer="owner"
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        with ZipFile(BytesIO(body)) as archive:
            manifest = loads(archive.read("manifest.json"))
            self.assertEqual(
                set(manifest), {"version", "exported_at", "posts", "albums"}
            )
            self.assertEqual(manifest["version"], 1)
            self.assertEqual(
                manifest["albums"],
                [{"id": str(self.album.id), "name": self.album.name}],
            )
            post = manifest["posts"][0]
            self.assertEqual(
                set(post),
                {
                    "id",
                    "author_id",
                    "text",
                    "event_date",
                    "created_at",
                    "updated_at",
                    "album_id",
                    "attachments",
                },
            )
            self.assertEqual(post["event_date"], "2026-07-12")
            self.assertEqual(post["created_at"], "2026-07-13T00:00:00+00:00")
            photo, video = post["attachments"]
            self.assertEqual(photo["type"], "photo")
            self.assertEqual(video["type"], "video")
            self.assertEqual(video["duration_ms"], 900)
            self.assertTrue(
                all(name.startswith("posts/") for name in archive.namelist()[1:])
            )
            self.assertEqual(archive.read(photo["path"]), self.original)
            self.assertEqual(archive.read(video["path"]), self.video)
            self.assertNotIn(str(self.photo.storage_key), str(manifest))
            self.assertNotIn(str(self.video_key), str(manifest))

    async def test_missing_empty_and_oversized_album_fail_before_stream(self) -> None:
        status, _, _ = await request(app, "GET", self.album_url)
        self.assertEqual(status, 401)
        self.repo.album_photos.assert_not_awaited()
        self.repo.album_exists.return_value = False
        status, _, _ = await request(app, "GET", self.album_url, bearer="member")
        self.assertEqual(status, 404)
        self.repo.album_exists.return_value = True
        self.repo.album_photos.return_value = []
        status, _, _ = await request(app, "GET", self.album_url, bearer="member")
        self.assertEqual(status, 404)
        self.repo.album_photos.return_value = [self.photo] * (MAX_ALBUM_PHOTOS + 1)
        status, _, _ = await request(app, "GET", self.album_url, bearer="member")
        self.assertEqual(status, 413)
        self.repo.album_photos.return_value = [self.photo]
        self.storage.path(self.photo.storage_key).write_bytes(b"truncated")
        status, headers, body = await request(
            app, "GET", self.album_url, bearer="member"
        )
        self.assertEqual(status, 404)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertIn("detail", body)

    async def test_large_text_is_rejected_before_fetching_posts(self) -> None:
        with patch("app.services.exports.MAX_EXPORT_TEXT_BYTES", 1):
            status, _, _ = await request(
                app, "GET", "/api/v1/export.zip", bearer="owner"
            )
        self.assertEqual(status, 413)
        self.repo.visible_posts.assert_not_awaited()

    async def test_family_byte_limit_and_empty_family(self) -> None:
        with patch("app.services.exports.MAX_ARCHIVE_BYTES", 1):
            status, _, _ = await request(
                app, "GET", "/api/v1/export.zip", bearer="owner"
            )
        self.assertEqual(status, 413)
        self.repo.visible_posts.return_value = []
        status, _, body = await request(
            app, "GET", "/api/v1/export.zip", bearer="owner"
        )
        self.assertEqual(status, 200)
        with ZipFile(BytesIO(body)) as archive:
            self.assertEqual(archive.namelist(), ["manifest.json"])
            self.assertEqual(loads(archive.read("manifest.json"))["posts"], [])

    async def test_selected_photos_for_both_roles_keep_selection_order(self) -> None:
        second = SimpleNamespace(
            id=uuid4(), content_type="image/png", storage_key=uuid4(), size_bytes=3
        )
        self.storage.path(second.storage_key).write_bytes(b"png")
        self.repo.selected_visible_photos.return_value = [self.photo, second]
        for role in ("owner", "member"):
            status, headers, body = await request(
                app,
                "POST",
                "/api/v1/photo-archive/selection.zip",
                bearer=role,
                payload={"photo_ids": [str(second.id), str(self.photo.id)]},
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers[b"content-type"], b"application/zip")
            self.assertEqual(headers[b"cache-control"], b"private, no-store")
            self.assertEqual(int(headers[b"content-length"]), len(body))
            with ZipFile(BytesIO(body)) as archive:
                self.assertEqual(
                    archive.namelist(), ["photo-001.png", "photo-002.heic"]
                )
                self.assertEqual(archive.read("photo-001.png"), b"png")
                self.assertEqual(archive.read("photo-002.heic"), self.original)
        self.repo.selected_visible_photos.assert_awaited_with(
            [second.id, self.photo.id]
        )

    async def test_selection_rejects_bad_shape_and_unauthenticated_access(self) -> None:
        url = "/api/v1/photo-archive/selection.zip"
        photo_id = str(self.photo.id)
        status, _, _ = await request(
            app, "POST", url, payload={"photo_ids": [photo_id]}
        )
        self.assertEqual(status, 401)
        for ids in (
            [],
            [photo_id, photo_id],
            ["not-a-uuid"],
            [str(uuid4()) for _ in range(21)],
        ):
            with self.subTest(ids=ids):
                status, _, _ = await request(
                    app, "POST", url, bearer="member", payload={"photo_ids": ids}
                )
                self.assertEqual(status, 422)
        status, _, _ = await request(
            app,
            "POST",
            url,
            bearer="member",
            payload={"photo_ids": ["x" * 4096]},
        )
        self.assertEqual(status, 413)
        self.repo.selected_visible_photos.assert_not_awaited()

    async def test_selection_never_returns_partial_zip(self) -> None:
        url = "/api/v1/photo-archive/selection.zip"
        ids = {"photo_ids": [str(self.photo.id), str(uuid4())]}
        self.repo.selected_visible_photos.return_value = [self.photo]
        status, headers, body = await request(
            app, "POST", url, bearer="member", payload=ids
        )
        self.assertEqual(status, 404)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertIn("detail", body)

        ids["photo_ids"].pop()
        with patch("app.services.exports.MAX_SELECTION_BYTES", 1):
            status, _, _ = await request(app, "POST", url, bearer="member", payload=ids)
            self.assertEqual(status, 413)
        self.storage.path(self.photo.storage_key).unlink()
        status, _, _ = await request(app, "POST", url, bearer="member", payload=ids)
        self.assertEqual(status, 404)
