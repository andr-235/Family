from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from io import BytesIO
from json import loads
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import BinaryIO
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4
from zipfile import ZipFile

from app.infrastructure.http.dependencies import (
    get_auth_service,
    get_exports_service,
    get_photos_service,
)
from app.infrastructure.http.file_responses import open_zip
from app.infrastructure.media_storage import MediaStorage
from app.services.exports import ExportsService
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def _transaction():
    yield


class ExportsTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.storage = MediaStorage(self.folder)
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
        app.dependency_overrides[get_exports_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)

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

    async def test_zip_setup_failure_returns_503_for_both_routes(self) -> None:
        photos = AsyncMock()
        app.dependency_overrides[get_photos_service] = lambda: photos
        for target in ("TemporaryDirectory", "Path.open"):
            for method, url, payload in (
                ("GET", "/api/v1/export.zip", None),
                ("POST", "/api/v1/photos/zip", {"post_id": str(self.post.id)}),
            ):
                with (
                    self.subTest(target=target, method=method),
                    patch(
                        f"app.infrastructure.http.file_responses.{target}",
                        side_effect=PermissionError("private path"),
                    ),
                ):
                    status, headers, body = await request(
                        app, method, url, bearer="owner", payload=payload
                    )
                    self.assertEqual(status, 503)
                    self.assertEqual(headers[b"cache-control"], b"private, no-store")
                    self.assertEqual(body, {"detail": "Не удалось подготовить ZIP."})
        self.repo.visible_posts.assert_not_awaited()
        photos.zip.assert_not_awaited()

    async def test_stream_error_leaves_context_unchanged_and_removes_temp_file(
        self,
    ) -> None:
        files: list[BinaryIO] = []

        async def write_zip(file: BinaryIO) -> int:
            files.append(file)
            return file.write(b"bytes")

        with self.assertRaisesRegex(OSError, "stream failed"):
            async with open_zip(write_zip, "test.zip"):
                output = files[0]
                self.assertFalse(output.closed)
                raise OSError("stream failed")

        self.assertTrue(output.closed)
        self.assertFalse(Path(output.name).exists())
        async with open_zip(write_zip, "another.zip"):
            self.assertFalse(files[1].closed)

    async def test_large_text_is_rejected_before_fetching_posts(self) -> None:
        with patch("app.services.exports.MAX_EXPORT_TEXT_BYTES", 1):
            status, _, _ = await request(
                app, "GET", "/api/v1/export.zip", bearer="owner"
            )
        self.assertEqual(status, 413)
        self.repo.visible_posts.assert_not_awaited()

    async def test_text_growth_between_queries_is_checked_before_media(self) -> None:
        self.post.text = "é"
        extra = SimpleNamespace(
            **dict(vars(self.post), id=uuid4(), text="🦊", photos=[], video_key=None)
        )
        self.repo.visible_text_bytes.return_value = 2
        self.repo.visible_posts.return_value = [
            (self.post, self.album),
            (extra, self.album),
        ]

        with (
            patch("app.services.exports.MAX_EXPORT_TEXT_BYTES", 5),
            patch.object(self.storage, "path") as resolve_media,
            patch("app.services.exports.write_family_zip") as write_zip,
        ):
            status, _, _ = await request(
                app, "GET", "/api/v1/export.zip", bearer="owner"
            )
        self.assertEqual(status, 413)
        self.repo.visible_posts.assert_awaited_once()
        resolve_media.assert_not_called()
        write_zip.assert_not_called()

        with patch("app.services.exports.MAX_EXPORT_TEXT_BYTES", 6):
            status, _, body = await request(
                app, "GET", "/api/v1/export.zip", bearer="owner"
            )
        self.assertEqual(status, 200)
        with ZipFile(BytesIO(body)) as archive:
            posts = loads(archive.read("manifest.json"))["posts"]
        self.assertEqual([post["text"] for post in posts], ["é", "🦊"])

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
