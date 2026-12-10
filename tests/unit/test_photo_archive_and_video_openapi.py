from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from hashlib import sha256
from io import BytesIO
from unittest import IsolatedAsyncioTestCase
from unittest.mock import create_autospec, patch
from uuid import UUID, uuid4

from app.infrastructure.media_storage import MediaStorage
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.photos import PhotosRepository
from app.services.photos import PhotosService
from app.services.post_views import PhotoView
from main import app


class PhotoArchiveTest(IsolatedAsyncioTestCase):
    async def test_hashes_legacy_file_between_read_and_write_transactions(self) -> None:
        repo = create_autospec(PhotosRepository, instance=True)
        storage = create_autospec(MediaStorage, instance=True)
        events: list[str] = []
        author_id, post_id, photo_id, key = uuid4(), uuid4(), uuid4(), uuid4()
        photo = PostPhoto(
            id=photo_id, storage_key=key, position=1, content_type="image/jpeg"
        )
        post = Post(
            id=post_id,
            author_id=author_id,
            created_at=datetime.now(UTC),
            photos=[photo],
        )
        transactions = 0

        @asynccontextmanager
        async def begin() -> AsyncIterator[None]:
            nonlocal transactions
            transactions += 1
            events.append(f"begin {transactions}")
            try:
                yield
            finally:
                events.append(f"end {transactions}")

        async def load(*_args: object, **_kwargs: object) -> list[tuple[Post, bool]]:
            events.append("select")
            return [(post, True)]

        digest = sha256(b"old photo").hexdigest()

        def open_file(storage_key: UUID) -> BytesIO:
            events.append("hash")
            self.assertEqual(storage_key, key)
            return BytesIO(b"old photo")

        async def save(digests: dict[UUID, str]) -> None:
            events.append("update")
            self.assertEqual(digests, {photo_id: digest})

        repo.list_archive.side_effect = load
        storage.open.side_effect = open_file
        repo.save_photo_digests.side_effect = save
        service = PhotosService(repo, storage, begin)

        page = await service.archive_page(author_id, 20, 0)
        self.assertEqual(
            events, ["begin 1", "select", "end 1", "hash", "begin 2", "update", "end 2"]
        )
        self.assertTrue(page.items[0].is_favorite)
        self.assertEqual(
            page.items[0].attachments,
            [PhotoView(photo_id, 1, "image/jpeg", digest)],
        )

        events.clear()
        photo.sha256 = digest
        storage.open.reset_mock()
        repo.save_photo_digests.reset_mock()
        with patch("app.services.photos.photo_fingerprints") as fingerprints:
            await service.archive_page(author_id, 20, 0)
        fingerprints.assert_not_called()
        self.assertEqual(events, ["begin 3", "select", "end 3"])
        storage.open.assert_not_called()
        repo.save_photo_digests.assert_not_awaited()


class VideoOpenApiTest(IsolatedAsyncioTestCase):
    def test_video_ranges_and_duration_limit_are_documented(self) -> None:
        paths = app.openapi()["paths"]
        video = paths["/api/v1/videos/{video_id}"]["get"]["responses"]
        original_types = {"video/mp4", "video/webm"}
        self.assertEqual(set(video["200"]["content"]), original_types)
        partial = video["206"]["content"]
        self.assertEqual(set(partial), original_types | {"multipart/byteranges"})
        for variant in partial.values():
            self.assertEqual(variant["schema"], {"type": "string", "format": "binary"})
        upload = paths["/api/v1/videos"]["post"]["responses"]
        self.assertIn("длительность видео", upload["422"]["description"])
        self.assertIn("временно недоступна", upload["503"]["description"])
