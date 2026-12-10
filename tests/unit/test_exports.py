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
from app.infrastructure.photos.storage import MAX_PHOTO_BYTES
from app.services import exports as exports_module
from app.services.errors import ArchiveLimitError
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
            self.assertIsNone(post["updated_at"])
            self.assertEqual(post["id"], str(self.post.id))
            self.assertEqual(post["author_id"], str(self.post.author_id))
            self.assertEqual(post["album_id"], str(self.album.id))
            self.assertTrue(manifest["exported_at"].endswith("+00:00"))
            photo, video = post["attachments"]
            self.assertEqual(
                set(photo),
                {"id", "type", "position", "content_type", "size_bytes", "path"},
            )
            self.assertEqual(
                (photo["id"], photo["type"], photo["position"]),
                (str(self.photo.id), "photo", 1),
            )
            self.assertEqual(
                (photo["content_type"], photo["size_bytes"]),
                ("image/heic", 14),
            )
            self.assertEqual(
                photo["path"], f"posts/{self.post.id}/photo-01-{self.photo.id}.heic"
            )
            self.assertEqual(
                set(video),
                {"type", "content_type", "size_bytes", "duration_ms", "path"},
            )
            self.assertEqual(
                (video["type"], video["content_type"], video["size_bytes"]),
                ("video", "video/mp4", len(self.video)),
            )
            self.assertEqual(video["path"], f"posts/{self.post.id}/video.mp4")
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

    def make_post(self, **overrides) -> SimpleNamespace:
        values = dict(
            vars(self.post),
            photos=[],
            video_key=None,
            video_content_type=None,
            video_size_bytes=None,
            video_duration_ms=None,
            event_date=None,
            updated_at=None,
            text=None,
        )
        values.update(overrides)
        return SimpleNamespace(**values)

    async def write_export(self, rows: list, *, text_bytes: int = 0) -> bytes:
        self.repo.visible_text_bytes.return_value = text_bytes
        self.repo.visible_posts.return_value = rows
        output = BytesIO()
        await self.service.family_zip(output)
        return output.getvalue()

    async def test_preflight_queries_use_the_post_cap(self) -> None:
        rows = [(self.post, self.album)]
        self.repo.visible_text_bytes.side_effect = lambda limit: (
            3 if limit == exports_module.MAX_EXPORT_POSTS + 1 else 10**9
        )
        self.repo.visible_posts.side_effect = lambda limit: (
            rows if limit == exports_module.MAX_EXPORT_POSTS + 1 else []
        )
        output = BytesIO()
        await self.service.family_zip(output)
        manifest = loads(ZipFile(BytesIO(output.getvalue())).read("manifest.json"))
        self.assertEqual(
            [post["id"] for post in manifest["posts"]], [str(self.post.id)]
        )

    async def test_exact_text_limit_is_allowed(self) -> None:
        self.post.text = "ab"
        with patch("app.services.exports.MAX_EXPORT_TEXT_BYTES", 2):
            body = await self.write_export([(self.post, self.album)], text_bytes=2)
        manifest = loads(ZipFile(BytesIO(body)).read("manifest.json"))
        self.assertEqual(manifest["posts"][0]["text"], "ab")

    async def test_post_count_boundary(self) -> None:
        first = self.make_post(id=uuid4())
        second = self.make_post(id=uuid4())
        with patch("app.services.exports.MAX_EXPORT_POSTS", 1):
            limit = exports_module.MAX_EXPORT_POSTS + 1
            self.repo.visible_text_bytes.side_effect = lambda value: (
                0 if value == limit else 10**9
            )
            rows = [(first, None)]
            self.repo.visible_posts.side_effect = lambda value: (
                rows if value == limit else []
            )
            output = BytesIO()
            await self.service.family_zip(output)
            manifest = loads(ZipFile(BytesIO(output.getvalue())).read("manifest.json"))
            self.assertEqual(
                [post["id"] for post in manifest["posts"]], [str(first.id)]
            )

            rows[:] = [(first, None), (second, None)]
            with self.assertRaises(ArchiveLimitError):
                await self.service.family_zip(BytesIO())

    async def test_attachment_count_boundary(self) -> None:
        with patch("app.services.exports.MAX_EXPORT_ATTACHMENTS", 1):
            body = await self.write_export(
                [(self.make_post(photos=[self.photo]), None)]
            )
            manifest = loads(ZipFile(BytesIO(body)).read("manifest.json"))
            self.assertEqual(len(manifest["posts"][0]["attachments"]), 1)

            second = SimpleNamespace(**vars(self.photo))
            second.id = uuid4()
            second.position = 2
            second.storage_key = uuid4()
            self.storage.path(second.storage_key).write_bytes(self.original)
            with self.assertRaises(ArchiveLimitError):
                await self.write_export(
                    [(self.make_post(photos=[self.photo, second]), None)]
                )

    async def test_archive_byte_limit_is_exclusive(self) -> None:
        total = self.photo.size_bytes + len(self.video)
        with patch("app.services.exports.MAX_ARCHIVE_BYTES", total):
            await self.write_export([(self.post, self.album)])
        with patch("app.services.exports.MAX_ARCHIVE_BYTES", total - 1):
            with self.assertRaises(ArchiveLimitError):
                await self.write_export([(self.post, self.album)])

    async def test_posts_without_album_dates_and_update_time_are_encoded(self) -> None:
        plain = self.make_post()
        updated = self.make_post(
            id=uuid4(), updated_at=datetime(2026, 7, 14, 12, 30, tzinfo=UTC)
        )
        body = await self.write_export([(plain, None), (updated, None)])
        manifest = loads(ZipFile(BytesIO(body)).read("manifest.json"))
        first, second = manifest["posts"]
        self.assertEqual(
            (first["event_date"], first["updated_at"], first["album_id"]),
            (None, None, None),
        )
        self.assertEqual(second["updated_at"], "2026-07-14T12:30:00+00:00")
        self.assertEqual(manifest["albums"], [])

    async def test_video_metadata_is_validated_before_writing(self) -> None:
        base = dict(
            video_key=self.video_key,
            video_content_type="video/mp4",
            video_size_bytes=len(self.video),
            video_duration_ms=1,
        )
        for overrides in (
            {"video_content_type": None},
            {"video_content_type": "video/wmv"},
            {"video_size_bytes": None},
            {"video_size_bytes": 0},
        ):
            with self.subTest(overrides=overrides):
                with self.assertRaises(FileNotFoundError):
                    await self.write_export(
                        [(self.make_post(**{**base, **overrides}), None)]
                    )

        tiny_key = uuid4()
        self.storage.path(tiny_key).write_bytes(b"x")
        body = await self.write_export(
            [
                (
                    self.make_post(
                        video_key=tiny_key,
                        video_content_type="video/webm",
                        video_size_bytes=1,
                    ),
                    None,
                )
            ]
        )
        manifest = loads(ZipFile(BytesIO(body)).read("manifest.json"))
        video = manifest["posts"][0]["attachments"][0]
        self.assertEqual(video["path"], f"posts/{self.post.id}/video.webm")
        self.assertEqual(video["size_bytes"], 1)

    async def test_photo_metadata_is_validated_before_writing(self) -> None:
        def photo(**overrides) -> SimpleNamespace:
            return SimpleNamespace(**{**vars(self.photo), **overrides})

        for broken in (
            photo(content_type="image/gif"),
            photo(size_bytes=0),
            photo(size_bytes=MAX_PHOTO_BYTES + 1),
        ):
            with self.subTest(photo=broken):
                with self.assertRaises(FileNotFoundError):
                    await self.write_export([(self.make_post(photos=[broken]), None)])

        tiny_key = uuid4()
        self.storage.path(tiny_key).write_bytes(b"x")
        with patch("app.services.exports.MAX_PHOTO_BYTES", 1):
            body = await self.write_export(
                [
                    (
                        self.make_post(
                            photos=[photo(storage_key=tiny_key, size_bytes=1)]
                        ),
                        None,
                    )
                ]
            )
        manifest = loads(ZipFile(BytesIO(body)).read("manifest.json"))
        self.assertEqual(manifest["posts"][0]["attachments"][0]["size_bytes"], 1)

        with patch("app.services.exports.MAX_PHOTO_BYTES", self.photo.size_bytes):
            await self.write_export([(self.make_post(photos=[self.photo]), None)])
