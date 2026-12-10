from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4
from zipfile import ZipFile

from app.infrastructure.http.dependencies import get_auth_service, get_photos_service
from app.infrastructure.http.file_responses import _archive_slot
from app.infrastructure.media_storage import MediaStorage
from app.infrastructure.photos.storage import save_photo
from app.models.post_photo import PostPhoto
from app.repositories.photos import PhotosRepository
from app.services.errors import ArchiveLimitError
from app.services.photos import (
    MAX_ALBUM_PHOTOS,
    MAX_ALBUM_ZIP_BYTES,
    MAX_PHOTOS,
    PhotosService,
)
from main import app
from tests.http_helpers import png, request


@asynccontextmanager
async def transaction():
    yield


class PhotoZipApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.storage = MediaStorage(Path(folder.name))
        self.repo = Mock(spec_set=PhotosRepository)
        auth = AsyncMock()
        accounts = {
            "owner": SimpleNamespace(id=uuid4()),
            "member": SimpleNamespace(id=uuid4()),
        }
        auth.current_account.side_effect = accounts.get
        service = PhotosService(self.repo, self.storage, transaction)
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_photos_service] = lambda: service
        self.addCleanup(app.dependency_overrides.clear)
        self.accounts = accounts
        self.post_id = uuid4()
        self.url = "/api/v1/photos/zip"
        self.payload = {"post_id": str(self.post_id)}
        self.album = SimpleNamespace(id=uuid4())

    def add_photos(self, *images: bytes) -> list[PostPhoto]:
        stored = [save_photo(self.storage, BytesIO(image)) for image in images]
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
        self.repo.list_visible_for_post.side_effect = lambda value: (
            photos if value == self.post_id else []
        )
        return photos

    async def test_both_participants_get_ordered_originals_and_safe_headers(
        self,
    ) -> None:
        originals = (png("blue"), png("red"))
        self.add_photos(*originals)
        for bearer in ("owner", "member"):
            directory = TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            with patch(
                "app.infrastructure.http.file_responses.TemporaryDirectory",
                return_value=directory,
            ):
                status, headers, body = await request(
                    app, "POST", self.url, payload=self.payload, bearer=bearer
                )
            self.assertFalse(Path(directory.name).exists())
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
        self.assertEqual(
            (await request(app, "POST", self.url, payload=self.payload))[0], 401
        )
        self.assertEqual(
            (
                await request(
                    app, "POST", self.url, payload=self.payload, bearer="unknown"
                )
            )[0],
            401,
        )
        self.repo.list_visible_for_post.assert_not_awaited()
        self.add_photos()
        self.assertEqual(
            (
                await request(
                    app, "POST", self.url, payload=self.payload, bearer="owner"
                )
            )[0],
            404,
        )

    async def test_post_zip_accepts_one_and_maximum_photos(self) -> None:
        for count in (1, MAX_PHOTOS):
            with self.subTest(count=count):
                originals = [png() for _ in range(count)]
                self.add_photos(*originals)
                status, _, body = await request(
                    app, "POST", self.url, payload=self.payload, bearer="owner"
                )
                self.assertEqual(status, 200)
                with ZipFile(BytesIO(body)) as archive:
                    self.assertEqual(len(archive.namelist()), count)

    async def test_zip_requires_exactly_one_valid_source(self) -> None:
        for payload in (
            {},
            {"post_id": "not-a-uuid"},
            {"post_id": None},
            {**self.payload, "album_id": str(uuid4())},
            {**self.payload, "photo_ids": None},
            {**self.payload, "unknown": True},
        ):
            status, _, _ = await request(
                app, "POST", self.url, bearer="owner", payload=payload
            )
            self.assertEqual(status, 422)
        self.repo.list_visible_for_post.assert_not_awaited()
        self.repo.album_photos.assert_not_awaited()
        self.repo.selected_visible_photos.assert_not_awaited()

    async def test_archive_busy_rejects_before_query(self) -> None:
        async with _archive_slot:
            status, _, _ = await request(
                app, "POST", self.url, bearer="owner", payload=self.payload
            )
        self.assertEqual(status, 429)
        self.repo.list_visible_for_post.assert_not_awaited()

    async def test_photo_archive_query_validates_filters_and_uses_defaults(
        self,
    ) -> None:
        self.repo.list_archive.return_value = []
        url = "/api/v1/photo-archive"
        self.assertEqual((await request(app, "GET", url))[0], 401)
        for query in (
            "limit=0",
            "limit=101",
            "offset=-1",
            "month=2026-13",
            "month=0000-01",
        ):
            status, _, _ = await request(app, "GET", f"{url}?{query}", bearer="owner")
            self.assertEqual(status, 422)
        self.repo.list_archive.assert_not_awaited()
        status, _, body = await request(app, "GET", url, bearer="owner")
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {
                "items": [],
                "limit": 20,
                "offset": 0,
                "next_offset": None,
                "previous_offset": None,
            },
        )
        self.repo.list_archive.assert_awaited_once_with(
            self.accounts["owner"].id, 21, 0, month=None
        )
        status, _, body = await request(
            app, "GET", f"{url}?limit=2&offset=1&month=2026-03", bearer="member"
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {
                "items": [],
                "limit": 2,
                "offset": 1,
                "next_offset": None,
                "previous_offset": 0,
            },
        )
        self.repo.list_archive.assert_awaited_with(
            self.accounts["member"].id, 3, 1, month="2026-03"
        )

    async def test_missing_or_damaged_original_does_not_send_partial_zip(self) -> None:
        photos = self.add_photos(png("blue"), png("red"))
        path = self.storage.path(photos[1].storage_key)
        path.write_bytes(b"corrupt")
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        with patch(
            "app.infrastructure.http.file_responses.TemporaryDirectory",
            return_value=directory,
        ):
            status, headers, _ = await request(
                app, "POST", self.url, payload=self.payload, bearer="member"
            )
        self.assertFalse(Path(directory.name).exists())
        self.assertEqual(status, 404)
        self.assertNotIn(b"content-disposition", headers)
        path.unlink()
        self.assertEqual(
            (
                await request(
                    app, "POST", self.url, payload=self.payload, bearer="member"
                )
            )[0],
            404,
        )

    def add_heic(self) -> tuple[PostPhoto, bytes]:
        original = b"original-photo"
        photo = PostPhoto(
            id=uuid4(),
            position=1,
            content_type="image/heic",
            storage_key=uuid4(),
            size_bytes=len(original),
        )
        self.storage.path(photo.storage_key).write_bytes(original)
        return photo, original

    async def test_album_zip_for_both_roles_contains_exact_originals(self) -> None:
        photo, original = self.add_heic()
        self.repo.album_exists.side_effect = lambda value: value == self.album.id
        self.repo.album_photos.side_effect = lambda value, limit: (
            [photo] if value == self.album.id and limit == MAX_ALBUM_PHOTOS + 1 else []
        )
        for role in ("owner", "member"):
            with self.subTest(role=role):
                status, headers, body = await request(
                    app,
                    "POST",
                    self.url,
                    payload={"album_id": str(self.album.id)},
                    bearer=role,
                )
                self.assertEqual(status, 200)
                self.assertEqual(headers[b"content-type"], b"application/zip")
                self.assertEqual(headers[b"cache-control"], b"private, no-store")
                self.assertEqual(int(headers[b"content-length"]), len(body))
                expected = f'attachment; filename="family-album-{self.album.id}.zip"'
                self.assertEqual(headers[b"content-disposition"], expected.encode())
                with ZipFile(BytesIO(body)) as archive:
                    self.assertEqual(archive.namelist(), ["photo-001.heic"])
                    self.assertEqual(archive.read("photo-001.heic"), original)

    async def test_missing_empty_and_oversized_album_fail_before_stream(self) -> None:
        photo, _ = self.add_heic()

        def album_rows(rows: list[PostPhoto]):
            return lambda value, limit: (
                rows if value == self.album.id and limit == MAX_ALBUM_PHOTOS + 1 else []
            )

        status, _, _ = await request(
            app, "POST", self.url, payload={"album_id": str(self.album.id)}
        )
        self.assertEqual(status, 401)
        self.repo.album_photos.assert_not_awaited()
        self.repo.album_exists.side_effect = lambda value: False
        status, _, _ = await request(
            app,
            "POST",
            self.url,
            payload={"album_id": str(self.album.id)},
            bearer="member",
        )
        self.assertEqual(status, 404)
        self.repo.album_exists.side_effect = lambda value: value == self.album.id
        self.repo.album_photos.side_effect = album_rows([])
        status, _, _ = await request(
            app,
            "POST",
            self.url,
            payload={"album_id": str(self.album.id)},
            bearer="member",
        )
        self.assertEqual(status, 404)
        self.repo.album_photos.side_effect = album_rows(
            [photo] * (MAX_ALBUM_PHOTOS + 1)
        )
        status, _, _ = await request(
            app,
            "POST",
            self.url,
            payload={"album_id": str(self.album.id)},
            bearer="member",
        )
        self.assertEqual(status, 413)
        self.repo.album_photos.side_effect = album_rows([photo] * MAX_ALBUM_PHOTOS)
        status, _, body = await request(
            app,
            "POST",
            self.url,
            payload={"album_id": str(self.album.id)},
            bearer="member",
        )
        self.assertEqual(status, 200)
        with ZipFile(BytesIO(body)) as archive:
            self.assertEqual(len(archive.namelist()), MAX_ALBUM_PHOTOS)
        self.repo.album_photos.side_effect = album_rows([photo])
        self.storage.path(photo.storage_key).write_bytes(b"truncated")
        status, headers, body = await request(
            app,
            "POST",
            self.url,
            payload={"album_id": str(self.album.id)},
            bearer="member",
        )
        self.assertEqual(status, 404)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertIn("detail", body)

    async def test_album_byte_limit_is_enforced_before_writing(self) -> None:
        service = PhotosService(self.repo, self.storage, transaction)
        self.repo.album_exists.side_effect = lambda value: value == self.album.id
        photo = SimpleNamespace(
            storage_key=uuid4(),
            content_type="image/png",
            size_bytes=MAX_ALBUM_ZIP_BYTES,
        )
        self.repo.album_photos.side_effect = lambda value, limit: [photo]

        with patch("app.services.photos.write_photo_zip", return_value=0) as writer:
            self.assertEqual(await service.zip(BytesIO(), album_id=self.album.id), 0)
            self.assertEqual(writer.call_count, 1)

        photo.size_bytes = MAX_ALBUM_ZIP_BYTES + 1
        with patch("app.services.photos.write_photo_zip", return_value=0) as writer:
            with self.assertRaises(ArchiveLimitError):
                await service.zip(BytesIO(), album_id=self.album.id)
            writer.assert_not_called()

    async def test_selected_photos_for_both_roles_keep_selection_order(self) -> None:
        photo, original = self.add_heic()
        second = SimpleNamespace(
            id=uuid4(), content_type="image/png", storage_key=uuid4(), size_bytes=3
        )
        self.storage.path(second.storage_key).write_bytes(b"png")
        self.repo.selected_visible_photos.return_value = [photo, second]
        for role in ("owner", "member"):
            status, headers, body = await request(
                app,
                "POST",
                self.url,
                bearer=role,
                payload={"photo_ids": [str(second.id), str(photo.id)]},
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
                self.assertEqual(archive.read("photo-002.heic"), original)
        self.repo.selected_visible_photos.assert_awaited_with([second.id, photo.id])

    async def test_selection_rejects_bad_shape_and_unauthenticated_access(self) -> None:
        photo, _ = self.add_heic()
        url = self.url
        photo_id = str(photo.id)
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
        photo, _ = self.add_heic()
        url = self.url
        ids = {"photo_ids": [str(photo.id), str(uuid4())]}
        self.repo.selected_visible_photos.return_value = [photo]
        status, headers, body = await request(
            app, "POST", url, bearer="member", payload=ids
        )
        self.assertEqual(status, 404)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertIn("detail", body)

        ids["photo_ids"].pop()
        with patch("app.services.photos.MAX_SELECTION_BYTES", 1):
            status, _, _ = await request(app, "POST", url, bearer="member", payload=ids)
            self.assertEqual(status, 413)
        self.storage.path(photo.storage_key).unlink()
        status, _, _ = await request(app, "POST", url, bearer="member", payload=ids)
        self.assertEqual(status, 404)
