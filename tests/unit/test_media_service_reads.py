from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from pydantic import ValidationError

from app.infrastructure.media_storage import MediaStorage
from app.models.post import Post
from app.repositories.photos import PhotosRepository
from app.repositories.videos import VideosRepository
from app.schemas.videos import VideoUploadResponse
from app.services.photos import PhotosService, PhotoUploadNotFoundError
from app.services.videos import VideoNotFoundError, VideosService


class MediaServiceReadsTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.active = False
        self.storage = MediaStorage(Path("media"))

    @asynccontextmanager
    async def begin(self):
        self.assertFalse(self.active)
        self.active = True
        try:
            yield
        finally:
            self.active = False

    def inside_read_transaction(self, value):
        def read(*_args):
            self.assertTrue(self.active)
            return value

        return read

    async def test_photo_finishes_database_read_before_returning_file(self) -> None:
        owner_id, photo_id, key = uuid4(), uuid4(), uuid4()
        photo = SimpleNamespace(storage_key=key, content_type="image/png")
        for published in (True, False):
            with self.subTest(published=published):
                repo = Mock(spec_set=PhotosRepository)
                repo.get_visible.side_effect = self.inside_read_transaction(
                    photo if published else None
                )
                repo.find.side_effect = self.inside_read_transaction([photo])
                service = PhotosService(repo, self.storage, self.begin)
                self.assertEqual(
                    await service.original(owner_id, photo_id),
                    (self.storage.path(key), "image/png"),
                )
                self.assertFalse(self.active)
                self.assertEqual(repo.find.await_count, int(not published))

    async def test_video_finishes_database_read_before_returning_file(self) -> None:
        owner_id, video_id = uuid4(), uuid4()
        video = SimpleNamespace(content_type="video/mp4")
        for published in (True, False):
            with self.subTest(published=published):
                repo = Mock(spec_set=VideosRepository)
                repo.get_visible_type.side_effect = self.inside_read_transaction(
                    video.content_type if published else None
                )
                repo.find.side_effect = self.inside_read_transaction(video)
                service = VideosService(repo, self.storage, self.begin)
                self.assertEqual(
                    await service.original(owner_id, video_id),
                    (self.storage.path(video_id), "video/mp4"),
                )
                self.assertFalse(self.active)
                self.assertEqual(repo.find.await_count, int(not published))

    async def test_photo_expiring_while_waiting_for_lock_is_not_consumed(self) -> None:
        now = datetime(2026, 12, 9, tzinfo=UTC)
        expires_at = now + timedelta(seconds=1)
        owner_id, photo_id = uuid4(), uuid4()
        repo = Mock(spec_set=PhotosRepository)
        repo.find.return_value = [SimpleNamespace(expires_at=expires_at)]
        service = PhotosService(repo, self.storage, self.begin)
        with patch("app.services.photos.datetime") as clock:
            clock.now.side_effect = [now, expires_at]
            with self.assertRaises(PhotoUploadNotFoundError):
                await service.replace_attachments(owner_id, [photo_id], [])
        repo.find.assert_awaited_once_with(owner_id, [photo_id], now, lock=True)
        repo.remove.assert_not_awaited()

    async def test_video_expiring_while_waiting_for_lock_is_not_consumed(self) -> None:
        now = datetime(2026, 12, 9, tzinfo=UTC)
        expires_at = now + timedelta(seconds=1)
        owner_id, video_id = uuid4(), uuid4()
        repo = Mock(spec_set=VideosRepository)
        repo.find.return_value = SimpleNamespace(expires_at=expires_at)
        service = VideosService(repo, self.storage, self.begin)
        current_key = uuid4()
        post = Post(video_key=current_key)
        with patch("app.services.videos.datetime") as clock:
            clock.now.side_effect = [now, expires_at]
            with self.assertRaises(VideoNotFoundError):
                await service.update_attachment(post, owner_id, video_id)
        repo.find.assert_awaited_once_with(owner_id, video_id, now, lock=True)
        repo.remove.assert_not_awaited()
        self.assertEqual(post.video_key, current_key)

    def test_video_expiration_requires_a_timezone(self) -> None:
        video_id = uuid4()
        with self.assertRaises(ValidationError):
            VideoUploadResponse(video_id=video_id, expires_at=datetime(2026, 12, 9))
        video = VideoUploadResponse(
            video_id=video_id, expires_at=datetime(2026, 12, 9, tzinfo=UTC)
        )
        self.assertEqual(
            video.model_dump(mode="json")["expires_at"], "2026-12-09T00:00:00Z"
        )
