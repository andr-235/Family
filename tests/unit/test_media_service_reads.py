from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy.exc import DBAPIError

from app.infrastructure.media_storage import MediaStorage
from app.infrastructure.photos.storage import StoredPhoto
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.photos import PhotosRepository
from app.repositories.videos import VideosRepository
from app.schemas.videos import VideoUploadResponse
from app.services.errors import InvalidPostError
from app.services.photos import (
    UPLOAD_TTL as PHOTO_UPLOAD_TTL,
)
from app.services.photos import (
    PhotosService,
    PhotoUploadLimitError,
    PhotoUploadNotFoundError,
)
from app.services.videos import (
    UPLOAD_TTL,
    VideoNotFoundError,
    VideosService,
    VideoUploadLimitError,
)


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

    async def test_video_upload_records_owner_and_expires_after_ttl(self) -> None:
        owner_id, key = uuid4(), uuid4()
        now = datetime(2026, 12, 9, tzinfo=UTC)
        stored = SimpleNamespace(
            key=key, content_type="video/mp4", size_bytes=10, duration_ms=20
        )
        repo = Mock(spec_set=VideosRepository)
        locked = []
        repo.lock_owner.side_effect = locked.append

        def active(value, moment):
            self.assertEqual(value, owner_id)
            self.assertIsInstance(moment, datetime)
            return 0

        repo.active_count.side_effect = active
        storage = Mock(spec_set=MediaStorage)
        service = VideosService(repo, storage, self.begin)
        with (
            patch("app.services.videos.save_video", return_value=stored),
            patch("app.services.videos.datetime") as clock,
        ):
            clock.now.return_value = now
            video = await service.upload(owner_id, Mock())

        self.assertEqual(locked, [owner_id])
        self.assertEqual(
            (
                video.id,
                video.owner_id,
                video.content_type,
                video.size_bytes,
                video.duration_ms,
                video.expires_at,
            ),
            (key, owner_id, "video/mp4", 10, 20, now + UPLOAD_TTL),
        )
        self.assertEqual(repo.add.call_args.args, (video,))
        storage.remove.assert_not_called()

    async def test_video_upload_rejects_the_sixth_pending_upload(self) -> None:
        owner_id, key = uuid4(), uuid4()
        stored = SimpleNamespace(
            key=key, content_type="video/mp4", size_bytes=10, duration_ms=20
        )
        repo = Mock(spec_set=VideosRepository)
        repo.active_count.return_value = 5
        storage = Mock(spec_set=MediaStorage)
        service = VideosService(repo, storage, self.begin)
        with patch("app.services.videos.save_video", return_value=stored):
            with self.assertRaises(VideoUploadLimitError):
                await service.upload(owner_id, Mock())

        repo.add.assert_not_called()
        storage.remove.assert_called_once_with([key])

    async def test_video_upload_keeps_file_when_connection_was_lost(self) -> None:
        owner_id, key = uuid4(), uuid4()
        stored = SimpleNamespace(
            key=key, content_type="video/mp4", size_bytes=10, duration_ms=20
        )
        repo = Mock(spec_set=VideosRepository)
        repo.active_count.return_value = 0
        repo.add.side_effect = DBAPIError(
            "insert", {}, Exception("boom"), connection_invalidated=True
        )
        storage = Mock(spec_set=MediaStorage)
        service = VideosService(repo, storage, self.begin)
        with patch("app.services.videos.save_video", return_value=stored):
            with self.assertRaises(DBAPIError):
                await service.upload(owner_id, Mock())

        storage.remove.assert_not_called()

    async def test_video_upload_removes_file_on_database_errors(self) -> None:
        owner_id, key = uuid4(), uuid4()
        stored = SimpleNamespace(
            key=key, content_type="video/mp4", size_bytes=10, duration_ms=20
        )
        repo = Mock(spec_set=VideosRepository)
        repo.active_count.return_value = 0
        repo.add.side_effect = DBAPIError(
            "insert", {}, Exception("boom"), connection_invalidated=False
        )
        storage = Mock(spec_set=MediaStorage)
        service = VideosService(repo, storage, self.begin)
        with patch("app.services.videos.save_video", return_value=stored):
            with self.assertRaises(DBAPIError):
                await service.upload(owner_id, Mock())

        storage.remove.assert_called_once_with([key])

    async def test_photo_upload_records_owner_and_size(self) -> None:
        owner_id, key = uuid4(), uuid4()
        now = datetime(2026, 12, 9, tzinfo=UTC)
        stored = StoredPhoto(key, "image/png", 123, "digest")
        repo = Mock(spec_set=PhotosRepository)
        locked = []
        repo.lock_owner.side_effect = locked.append

        def active(value, moment):
            self.assertEqual(value, owner_id)
            self.assertIsInstance(moment, datetime)
            return 0

        repo.active_count.side_effect = active
        storage = Mock(spec_set=MediaStorage)
        service = PhotosService(repo, storage, self.begin)
        with (
            patch("app.services.photos.save_photo", return_value=stored),
            patch("app.services.photos.datetime") as clock,
        ):
            clock.now.return_value = now
            photo = await service.upload(owner_id, Mock())

        self.assertEqual(locked, [owner_id])
        self.assertEqual(
            (
                photo.owner_id,
                photo.storage_key,
                photo.content_type,
                photo.size_bytes,
                photo.sha256,
                photo.expires_at,
            ),
            (owner_id, key, "image/png", 123, "digest", now + PHOTO_UPLOAD_TTL),
        )
        self.assertEqual(repo.add.call_args.args, (photo,))
        storage.remove.assert_not_called()

    async def test_photo_upload_rejects_the_thirty_first_pending_upload(self) -> None:
        owner_id, key = uuid4(), uuid4()
        stored = StoredPhoto(key, "image/png", 123, "digest")
        repo = Mock(spec_set=PhotosRepository)
        repo.active_count.return_value = 30
        storage = Mock(spec_set=MediaStorage)
        service = PhotosService(repo, storage, self.begin)
        with patch("app.services.photos.save_photo", return_value=stored):
            with self.assertRaises(PhotoUploadLimitError):
                await service.upload(owner_id, Mock())

        repo.add.assert_not_called()
        storage.remove.assert_called_once_with([key])

    async def test_photo_upload_keeps_file_when_connection_was_lost(self) -> None:
        owner_id, key = uuid4(), uuid4()
        stored = StoredPhoto(key, "image/png", 123, "digest")
        repo = Mock(spec_set=PhotosRepository)
        repo.active_count.return_value = 0
        repo.add.side_effect = DBAPIError(
            "insert", {}, Exception("boom"), connection_invalidated=True
        )
        storage = Mock(spec_set=MediaStorage)
        service = PhotosService(repo, storage, self.begin)
        with patch("app.services.photos.save_photo", return_value=stored):
            with self.assertRaises(DBAPIError):
                await service.upload(owner_id, Mock())

        storage.remove.assert_not_called()

    async def test_photo_upload_removes_file_on_database_errors(self) -> None:
        owner_id, key = uuid4(), uuid4()
        stored = StoredPhoto(key, "image/png", 123, "digest")
        repo = Mock(spec_set=PhotosRepository)
        repo.active_count.return_value = 0
        repo.add.side_effect = DBAPIError(
            "insert", {}, Exception("boom"), connection_invalidated=False
        )
        storage = Mock(spec_set=MediaStorage)
        service = PhotosService(repo, storage, self.begin)
        with patch("app.services.photos.save_photo", return_value=stored):
            with self.assertRaises(DBAPIError):
                await service.upload(owner_id, Mock())

        storage.remove.assert_called_once_with([key])

    async def test_replacing_attachments_claims_only_new_files(self) -> None:
        owner_id, new_id, new_key = uuid4(), uuid4(), uuid4()
        existing = [
            PostPhoto(
                id=uuid4(),
                storage_key=uuid4(),
                position=1,
                content_type="image/png",
            )
        ]
        row = SimpleNamespace(
            id=new_id,
            storage_key=new_key,
            content_type="image/jpeg",
            size_bytes=42,
            sha256="new-digest",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        repo = Mock(spec_set=PhotosRepository)
        repo.find.return_value = [row]
        service = PhotosService(repo, Mock(spec_set=MediaStorage), self.begin)

        new, removed = await service.replace_attachments(
            owner_id, [existing[0].id, new_id], existing
        )

        self.assertEqual(removed, [])
        self.assertEqual([photo.position for photo in new], [1, 2])
        created = new[1]
        self.assertEqual(
            (
                created.id,
                created.storage_key,
                created.content_type,
                created.size_bytes,
                created.sha256,
            ),
            (new_id, new_key, "image/jpeg", 42, "new-digest"),
        )
        repo.find.assert_awaited_once()
        repo.remove.assert_awaited_once_with(row)

    async def test_replacing_attachments_without_new_files_skips_the_claim(
        self,
    ) -> None:
        owner_id = uuid4()
        existing = [
            PostPhoto(
                id=uuid4(),
                storage_key=uuid4(),
                position=1,
                content_type="image/png",
            )
        ]
        repo = Mock(spec_set=PhotosRepository)
        service = PhotosService(repo, Mock(spec_set=MediaStorage), self.begin)

        kept, removed = await service.replace_attachments(
            owner_id, [existing[0].id], existing
        )

        self.assertEqual((kept, removed), (existing, []))
        repo.find.assert_not_awaited()
        dropped, removed = await service.replace_attachments(owner_id, [], existing)
        self.assertEqual((dropped, removed), ([], existing))
        repo.find.assert_not_awaited()

    async def test_replacing_attachments_rejects_duplicates_before_claiming(
        self,
    ) -> None:
        repo = Mock(spec_set=PhotosRepository)
        service = PhotosService(repo, Mock(spec_set=MediaStorage), self.begin)
        duplicated = [uuid4(), uuid4()]
        duplicated.append(duplicated[0])
        with self.assertRaises(InvalidPostError):
            await service.replace_attachments(uuid4(), duplicated, [])
        repo.find.assert_not_awaited()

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
