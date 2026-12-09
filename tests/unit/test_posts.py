from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.maintenance import purge_detached_media
from app.infrastructure.http.dependencies import (
    get_auth_service,
    get_likes_service,
    get_photos_service,
    get_posts_service,
    get_videos_service,
)
from app.infrastructure.media_storage import MediaStorage
from app.models.album import Album
from app.models.media_cleanup import PendingMediaDeletion
from app.models.photo_upload import PhotoUpload
from app.models.post import Post
from app.models.post_like import PostLike
from app.models.post_photo import PostPhoto
from app.models.video_upload import VideoUpload
from app.repositories.albums import AlbumsRepository
from app.repositories.comments import CommentsRepository
from app.repositories.likes import LikesRepository
from app.repositories.photos import PhotosRepository
from app.repositories.posts import PostsRepository
from app.repositories.videos import VideosRepository
from app.schemas.posts import PostCreate, PostEdit
from app.services.albums import AlbumsService
from app.services.likes import LikesService
from app.services.photos import PhotosService
from app.services.posts import PostsService
from app.services.videos import VideosService
from main import app
from tests.http_helpers import photo_refs, png, post_photos, post_video, request

POSTS = "/api/v1/posts"


class MemoryPosts:
    def __init__(self) -> None:
        self.posts = {}
        self.detached: dict[UUID, PendingMediaDeletion] = {}
        self.saved: dict[UUID, set[UUID]] = {}

    def queue_media_cleanup(
        self, files: dict[UUID, tuple[int, bool]], now: datetime
    ) -> None:
        for key, (size, is_video) in files.items():
            self.detached[key] = PendingMediaDeletion(
                storage_key=key, size_bytes=size, is_video=is_video, attempted_at=now
            )

    async def lock_media_cleanup(self, limit: int) -> list[PendingMediaDeletion]:
        return sorted(self.detached.values(), key=lambda row: row.attempted_at)[:limit]

    async def finish_media_cleanup(self, item: PendingMediaDeletion) -> None:
        del self.detached[item.storage_key]

    def add(self, post: Post) -> None:
        self.posts[post.id] = post

    async def list_visible(self, limit, offset, *, pin_first=False):
        posts = [post for post in self.posts.values() if post.deleted_at is None]
        posts.sort(
            key=lambda post: (
                pin_first and bool(post.pinned),
                post.created_at,
                post.id,
            ),
            reverse=True,
        )
        return posts[offset : offset + limit]

    async def list_visible_cursor(self, limit, *, snapshot, after, pinned_id, first):
        posts = await self.list_visible(len(self.posts), 0, pin_first=first)
        return [
            post
            for post in posts
            if post.id != pinned_id
            and post.created_at <= snapshot
            and (after is None or (post.created_at, post.id) < after)
        ][:limit]

    async def lock_feed_pin(self):
        pass

    async def clear_other_pin(self, post_id):
        for post in self.posts.values():
            if post.id != post_id:
                post.pinned = False

    async def list_post_albums(self, post_ids):
        return {}

    async def favorite_ids(self, post_ids, reader_id):
        return self.saved.get(reader_id, set()).intersection(post_ids)

    async def unread_comments(self, post_ids, reader_id):
        return {}

    async def lock_pending_deletions(self, limit: int) -> list[Post]:
        return [post for post in self.posts.values() if post.deleted_at is not None][
            :limit
        ]

    async def remove(self, post: Post) -> None:
        del self.posts[post.id]

    async def get_for_update(self, post_id):
        return self.posts.get(post_id)

    async def get_visible(self, post_id):
        post = self.posts.get(post_id)
        return post if post is not None and post.deleted_at is None else None


class MemoryPhotoUploads:
    def __init__(self, posts: MemoryPosts) -> None:
        self.posts = posts
        self.rows: dict[UUID, PhotoUpload] = {}

    async def get_visible(self, photo_id):
        posts = self.posts.posts.values()
        return next(
            (
                photo
                for post in posts
                if post is not None and post.deleted_at is None
                for photo in post.photos
                if photo.id == photo_id
            ),
            None,
        )

    async def lock_owner(self, _owner_id: UUID) -> None:
        pass

    async def active_count(self, owner_id: UUID, now: datetime) -> int:
        return sum(
            photo.owner_id == owner_id and photo.expires_at > now
            for photo in self.rows.values()
        )

    def add(self, photo: PhotoUpload) -> None:
        self.rows[photo.id] = photo

    async def find(
        self, owner_id: UUID, ids: list[UUID], now: datetime, *, lock: bool = False
    ) -> list[PhotoUpload]:
        return [
            photo
            for photo in self.rows.values()
            if photo.owner_id == owner_id and photo.id in ids and photo.expires_at > now
        ]

    async def expired(self, now: datetime) -> list[PhotoUpload]:
        return [photo for photo in self.rows.values() if photo.expires_at <= now]

    async def remove(self, photo: PhotoUpload) -> None:
        self.rows.pop(photo.id)


class MemoryLikes:
    def __init__(self, posts: MemoryPosts) -> None:
        self.posts = posts

    async def lock_visible_post_author(self, post_id):
        post = await self.posts.get_visible(post_id)
        return post.author_id if post is not None else None

    async def set_post_like(self, post_id, account_id, like):
        await self.remove_post_like(post_id, account_id)
        self.posts.posts[post_id].likes.append(
            PostLike(post_id=post_id, account_id=account_id, type=like)
        )

    async def remove_post_like(self, post_id, account_id):
        post = self.posts.posts[post_id]
        post.likes = [item for item in post.likes if item.account_id != account_id]


class MemoryVideos:
    def __init__(self, posts: MemoryPosts) -> None:
        self.posts = posts
        self.rows: dict[UUID, VideoUpload] = {}

    async def lock_owner(self, _owner_id: UUID) -> None:
        pass

    async def active_count(self, owner_id, now):
        return sum(
            video.owner_id == owner_id and video.expires_at > now
            for video in self.rows.values()
        )

    def add(self, video):
        self.rows[video.id] = video

    async def find(self, owner_id, video_id, now, *, lock=False):
        video = self.rows.get(video_id)
        if video and video.owner_id == owner_id and video.expires_at > now:
            return video
        return None

    async def get_visible_type(self, video_id):
        return next(
            (
                post.video_content_type
                for post in self.posts.posts.values()
                if post.deleted_at is None and post.video_key == video_id
            ),
            None,
        )

    async def expired(self, now):
        return [video for video in self.rows.values() if video.expires_at <= now]

    async def remove(self, video):
        self.rows.pop(video.id, None)


@asynccontextmanager
async def transaction():
    yield


class PostsApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.auth = AsyncMock()
        self.accounts = {
            "owner": SimpleNamespace(
                id=uuid4(),
                posts_seen_at=None,
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            ),
            "member": SimpleNamespace(
                id=uuid4(),
                posts_seen_at=None,
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            ),
        }
        self.auth.current_account.side_effect = self.accounts.get
        self.memory_posts = MemoryPosts()
        self.repo = Mock(spec_set=PostsRepository, wraps=self.memory_posts)
        self.storage = MediaStorage(self.root)
        storage = self.storage
        self.memory_uploads = MemoryPhotoUploads(self.memory_posts)
        photo_repo = Mock(spec_set=PhotosRepository, wraps=self.memory_uploads)
        self.upload_service = PhotosService(photo_repo, storage, transaction)
        self.memory_videos = MemoryVideos(self.memory_posts)
        video_repo = Mock(spec_set=VideosRepository, wraps=self.memory_videos)
        self.video_service = VideosService(video_repo, storage, transaction)
        self.album_repo = Mock(spec_set=AlbumsRepository)
        self.album_repo.get_assignment.return_value = None
        albums = AlbumsService(self.album_repo, transaction, self.repo)
        self.comments_repo = Mock(spec_set=CommentsRepository)
        self.comments_repo.list_ids.return_value = []
        self.service = PostsService(
            self.repo,
            transaction,
            self.upload_service,
            self.video_service,
            albums,
            self.comments_repo,
        )
        app.dependency_overrides[get_videos_service] = lambda: self.video_service
        app.dependency_overrides[get_photos_service] = lambda: self.upload_service
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_posts_service] = lambda: self.service
        likes = LikesService(
            Mock(spec_set=LikesRepository, wraps=MemoryLikes(self.memory_posts)),
            transaction,
        )
        app.dependency_overrides[get_likes_service] = lambda: likes
        self.addCleanup(app.dependency_overrides.clear)

    async def call(self, method, path=POSTS, *, bearer: str | None = "owner", **kwargs):
        return await request(app, method, path, bearer=bearer, **kwargs)

    async def test_feed_labels_new_foreign_posts_against_saved_boundary(self) -> None:
        owner = self.accounts["owner"]
        member = self.accounts["member"]
        boundary = datetime(2026, 6, 1, tzinfo=UTC)
        owner.posts_seen_at = boundary
        rows = [
            Post(
                id=uuid4(),
                author_id=member.id,
                text="new",
                photos=[],
                created_at=boundary + timedelta(seconds=1),
            ),
            Post(
                id=uuid4(),
                author_id=member.id,
                text="seen",
                photos=[],
                created_at=boundary,
            ),
            Post(
                id=uuid4(),
                author_id=owner.id,
                text="own",
                photos=[],
                created_at=boundary + timedelta(seconds=2),
            ),
        ]
        for post in rows:
            self.memory_posts.add(post)
        for query in ("", "?pagination=cursor"):
            for _ in range(2):
                status, _, body = await self.call("GET", POSTS + query)
                self.assertEqual(status, 200)
                self.assertEqual(
                    {item["text"]: item["is_new"] for item in body["items"]},
                    {"new": True, "seen": False, "own": False},
                )
        self.assertEqual(owner.posts_seen_at, boundary)
        status, _, body = await self.call("GET", bearer="member")
        self.assertEqual(status, 200)
        self.assertEqual(
            {item["text"]: item["is_new"] for item in body["items"]},
            {"new": False, "seen": False, "own": True},
        )

    async def upload_photo(self, original: bytes) -> UUID:
        status, headers, body = await self.call(
            "POST", "/api/v1/photos", form=[("file", original)]
        )
        self.assertEqual(status, 201)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(set(body), {"photo_id", "expires_at"})
        return UUID(body["photo_id"])

    async def test_uploaded_photos_are_private_then_attached_by_id_in_order(
        self,
    ) -> None:
        first_bytes, second_bytes = png("red"), png("blue")
        self.assertEqual(
            (
                await self.call(
                    "POST", "/api/v1/photos", bearer=None, form=[("file", first_bytes)]
                )
            )[0],
            401,
        )
        self.assertEqual(
            (
                await self.call(
                    "POST", "/api/v1/photos", form=[("file", b"not a photo")]
                )
            )[0],
            415,
        )
        first = await self.upload_photo(first_bytes)
        second = await self.upload_photo(second_bytes)
        pending = f"/api/v1/photos/{first}"
        self.assertEqual((await self.call("GET", pending, bearer="member"))[0], 404)
        self.assertEqual((await self.call("GET", pending))[2], first_bytes)

        payload = {
            "text": "поездка",
            "event_date": "2026-03-16",
            "attachments": photo_refs(second, first),
        }
        self.assertEqual(
            (await self.call("POST", bearer="member", payload=payload))[0], 404
        )
        self.assertEqual(
            (
                await self.call(
                    "POST", payload={"attachments": photo_refs(first, first)}
                )
            )[0],
            422,
        )
        status, _, created = await self.call("POST", payload=payload)
        self.assertEqual(status, 201)
        self.assertEqual(created["event_date"], "2026-03-16")
        self.assertEqual(
            [photo["id"] for photo in post_photos(created)], [str(second), str(first)]
        )
        self.assertEqual([photo["position"] for photo in post_photos(created)], [1, 2])
        self.assertEqual(
            (await self.call("GET", pending, bearer="member"))[2], first_bytes
        )
        self.assertEqual(
            (await self.call("GET", f"{pending}?variant=preview", bearer="member"))[0],
            200,
        )
        removed_url = f"{POSTS}/{created['id']}/photos/{first}"
        self.assertEqual((await self.call("GET", removed_url, bearer="member"))[0], 404)
        self.assertEqual(
            (await self.call("GET", post_photos(created)[0]["url"], bearer="member"))[
                2
            ],
            second_bytes,
        )
        self.assertEqual((await self.call("POST", payload=payload))[0], 404)

        third = await self.upload_photo(png("green"))
        path = f"{POSTS}/{created['id']}"
        status, _, changed = await self.call(
            "PATCH",
            path,
            payload={"attachments": photo_refs(third, second)},
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            [photo["id"] for photo in post_photos(changed)], [str(third), str(second)]
        )
        self.assertEqual(
            (await self.call("GET", post_photos(created)[1]["url"], bearer="member"))[
                0
            ],
            404,
        )

    async def test_photo_id_does_not_bypass_post_visibility(self) -> None:
        photo_id = await self.upload_photo(png())
        _, _, post = await self.call(
            "POST", payload={"attachments": photo_refs(photo_id)}
        )
        photo_url = f"/api/v1/photos/{photo_id}"
        post_url = f"{POSTS}/{post['id']}"
        self.assertEqual(post_photos(post)[0]["url"], photo_url)
        self.assertEqual((await self.call("GET", photo_url, bearer=None))[0], 401)
        self.assertEqual((await self.call("DELETE", post_url))[0], 204)
        for url in (
            photo_url,
            f"{photo_url}?variant=preview",
            f"{photo_url}?variant=display",
        ):
            self.assertEqual((await self.call("GET", url, bearer="member"))[0], 404)
        self.assertEqual(list(self.root.iterdir()), [])

    async def test_expired_upload_is_hidden_and_removed_from_storage(self) -> None:
        identifier = await self.upload_photo(png())
        pending = self.memory_uploads.rows[identifier]
        file = self.storage.path(pending.storage_key)
        pending.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        self.assertTrue(file.is_file())
        self.assertEqual(
            (await self.call("GET", f"/api/v1/photos/{identifier}"))[0], 404
        )
        self.assertEqual(
            (await self.call("POST", payload={"attachments": photo_refs(identifier)}))[
                0
            ],
            404,
        )
        await self.upload_service.purge_expired()
        self.assertFalse(file.exists())
        self.assertNotIn(identifier, self.memory_uploads.rows)

    @patch("app.infrastructure.video_storage._probe", return_value=1250)
    async def test_video_is_private_seekable_and_deleted(self, _probe: Mock) -> None:
        mp4 = b"\0\0\0\x14ftypisom\0\0\0\0mp42"
        status, _, upload = await self.call(
            "POST", "/api/v1/videos", form=[("file", mp4)]
        )
        self.assertEqual(status, 201)
        video_url = f"/api/v1/videos/{upload['video_id']}"
        self.assertEqual((await self.call("GET", video_url, bearer="member"))[0], 404)
        self.assertEqual((await self.call("GET", video_url))[2], mp4)
        payload = {"attachments": [{"type": "video", "id": upload["video_id"]}]}
        self.assertEqual(
            (await self.call("POST", bearer="member", payload=payload))[0], 404
        )
        status, _, created = await self.call("POST", payload=payload)
        self.assertEqual((await self.call("POST", payload=payload))[0], 404)
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        video = post_video(created)
        url = video["url"]
        post = f"{POSTS}/{created['id']}"
        self.assertEqual(video["duration_ms"], 1250)
        self.assertEqual((await self.call("GET", url, bearer=None))[0], 401)
        status, headers, data = await self.call(
            "GET", url, bearer="member", extra_headers=((b"range", b"bytes=4-7"),)
        )
        self.assertEqual(status, 206)
        self.assertEqual(data, b"ftyp")
        self.assertEqual(headers[b"content-range"], b"bytes 4-7/20")
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(headers[b"content-type"], b"video/mp4")

        original = self.root / UUID(video["id"]).hex
        original.unlink()
        status, headers, body = await self.call("GET", url, bearer="member")
        self.assertEqual((status, body), (404, {"detail": "Видео не найдено."}))
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        original.write_bytes(mp4)

        remove = {"attachments": []}
        self.assertEqual(
            (await self.call("PATCH", post, bearer="member", payload=remove))[0], 403
        )
        self.assertEqual((await self.call("PATCH", post, payload=remove))[0], 422)
        self.assertEqual(
            (await self.call("PATCH", post, payload={"text": "kept"}))[0], 200
        )

        code, _, next_upload = await self.call(
            "POST", "/api/v1/videos", form=[("file", mp4)]
        )
        self.assertEqual(code, 201)
        status, _, replaced = await self.call(
            "PATCH",
            post,
            payload={"attachments": [{"type": "video", "id": next_upload["video_id"]}]},
        )
        self.assertEqual(status, 200)
        assert isinstance(replaced, dict)
        self.assertNotEqual(post_video(replaced)["id"], video["id"])
        self.assertEqual((await self.call("GET", url))[0], 404)
        self.assertFalse((self.root / UUID(video["id"]).hex).exists())
        self.assertEqual((await self.call("DELETE", post))[0], 204)
        self.assertEqual(
            (await self.call("GET", post_video(replaced)["url"], bearer="member"))[0],
            404,
        )
        self.assertEqual(list(self.root.iterdir()), [])

    @patch("app.infrastructure.video_storage._probe", return_value=1250)
    async def test_typed_attachments_are_used_for_publish_read_and_edit(
        self, _probe: Mock
    ) -> None:
        photo_id = str(await self.upload_photo(png()))
        _, _, uploaded = await self.call(
            "POST", "/api/v1/videos", form=[("file", b"\0\0\0\x14ftypisom\0\0\0\0mp42")]
        )
        photo = {"type": "photo", "id": photo_id}
        video = {"type": "video", "id": uploaded["video_id"]}
        for invalid in (
            {"attachments": [photo, photo]},
            {"attachments": [video, video]},
            {"attachments": [{**photo, "type": "audio"}]},
            {"attachments": [photo], "photo_ids": [photo_id]},
        ):
            self.assertEqual((await self.call("POST", payload=invalid))[0], 422)
        status, _, created = await self.call(
            "POST", payload={"text": "рядом", "attachments": [photo, video]}
        )
        self.assertEqual(status, 201)
        attachments = created["attachments"]
        self.assertNotIn("photos", created)
        self.assertNotIn("video", created)
        self.assertEqual([entry["type"] for entry in attachments], ["photo", "video"])
        self.assertEqual(attachments[0]["photo"]["id"], photo_id)
        self.assertEqual(attachments[1]["video"]["id"], video["id"])
        post_url = f"{POSTS}/{created['id']}"
        self.assertEqual(
            (await self.call("GET", post_url, bearer="member"))[2]["attachments"],
            attachments,
        )
        self.assertEqual(
            (await self.call("GET", POSTS, bearer="member"))[2]["items"][0][
                "attachments"
            ],
            attachments,
        )
        self.assertEqual(
            (
                await self.call(
                    "PATCH", post_url, bearer="member", payload={"attachments": []}
                )
            )[0],
            403,
        )
        next_photo = {"type": "photo", "id": str(await self.upload_photo(png("blue")))}
        status, _, edited = await self.call(
            "PATCH", post_url, payload={"attachments": [next_photo, photo, video]}
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            [item["id"] for item in post_photos(edited)], [next_photo["id"], photo_id]
        )
        self.assertEqual(post_video(edited), attachments[1]["video"])
        for payload, expected in (
            ({"text": "новый текст"}, edited["attachments"]),
            ({"attachments": []}, []),
        ):
            status, _, result = await self.call("PATCH", post_url, payload=payload)
            self.assertEqual(status, 200)
            self.assertEqual(result["attachments"], expected)
        self.assertEqual(
            (await self.call("GET", attachments[0]["photo"]["url"]))[0], 404
        )
        self.assertEqual(
            (await self.call("GET", attachments[1]["video"]["url"]))[0], 404
        )

    @patch("app.infrastructure.video_storage._probe", return_value=1250)
    async def test_detached_media_cleanup_retries(self, _probe: Mock) -> None:
        photo_id = await self.upload_photo(png())
        photo_key = self.memory_uploads.rows[photo_id].storage_key
        mp4 = b"\0\0\0\x14ftypisom\0\0\0\0mp42"
        status, _, video = await self.call(
            "POST", "/api/v1/videos", form=[("file", mp4)]
        )
        self.assertEqual(status, 201)
        video_id = UUID(video["video_id"])
        status, _, post = await self.call(
            "POST",
            payload={
                "text": "kept",
                "attachments": [
                    *photo_refs(photo_id),
                    {"type": "video", "id": str(video_id)},
                ],
            },
        )
        self.assertEqual(status, 201)
        session = Mock(spec=AsyncSession)
        session.begin.side_effect = transaction

        with patch.object(self.storage, "remove", return_value=False):
            status, _, edited = await self.call(
                "PATCH", f"{POSTS}/{post['id']}", payload={"attachments": []}
            )
            self.assertEqual(status, 200)
            self.assertEqual(edited["attachments"], [])
            queued = self.memory_posts.detached
            self.assertEqual(set(queued), {photo_key, video_id})
            self.assertTrue(queued[video_id].is_video)
            self.assertFalse(queued[photo_key].is_video)
            self.assertEqual(queued[video_id].size_bytes, len(mp4))
            previous = queued[video_id].attempted_at
            await purge_detached_media(session, self.repo, self.storage)
            self.assertGreaterEqual(queued[video_id].attempted_at, previous)
            self.assertEqual(set(queued), {photo_key, video_id})
            self.assertTrue(self.storage.path(photo_key).exists())
            self.assertTrue(self.storage.path(video_id).exists())

        await purge_detached_media(session, self.repo, self.storage)
        self.assertEqual(queued, {})
        self.assertFalse(self.storage.path(photo_key).exists())
        self.assertFalse(self.storage.path(video_id).exists())

    async def test_unavailable_ffprobe_returns_503_without_creating_upload(
        self,
    ) -> None:
        mp4 = b"\0\0\0\x14ftypisom\0\0\0\0mp42"
        with (
            patch("app.infrastructure.video_storage.logger.error") as log,
            patch("app.infrastructure.video_storage.run") as run,
        ):
            for error in (FileNotFoundError, PermissionError, OSError):
                with self.subTest(error=error.__name__):
                    log.reset_mock()
                    run.side_effect = error("private path from OS")
                    status, headers, result = await self.call(
                        "POST", "/api/v1/videos", form=[("file", mp4)]
                    )
                    self.assertEqual(status, 503)
                    self.assertIn(b"no-store", headers[b"cache-control"])
                    self.assertEqual(
                        result, {"detail": "Проверка видео временно недоступна."}
                    )
                    self.assertEqual(self.memory_videos.rows, {})
                    self.assertEqual(list(self.root.iterdir()), [])
                    log.assert_called_once_with(
                        "FFprobe could not start; video validation is unavailable"
                    )

    async def test_invalid_video_upload_leaves_no_file(self) -> None:
        status, _, _ = await self.call("POST", "/api/v1/videos", form=[("file", png())])
        self.assertEqual(status, 415)
        self.assertEqual(list(self.root.iterdir()), [])

    @patch("app.infrastructure.video_storage._probe", return_value=1250)
    async def test_expired_video_is_hidden_and_cleaned(self, _probe: Mock) -> None:
        mp4 = b"\0\0\0\x14ftypisom\0\0\0\0mp42"
        status, _, upload = await self.call(
            "POST", "/api/v1/videos", form=[("file", mp4)]
        )
        self.assertEqual(status, 201)
        video_id = UUID(upload["video_id"])
        self.memory_videos.rows[video_id].expires_at = datetime.now(UTC) - timedelta(
            seconds=1
        )
        self.assertEqual((await self.call("GET", f"/api/v1/videos/{video_id}"))[0], 404)
        self.assertEqual(
            (
                await self.call(
                    "POST",
                    payload={"attachments": [{"type": "video", "id": str(video_id)}]},
                )
            )[0],
            404,
        )
        await self.video_service.purge_expired()
        self.assertFalse(self.storage.path(video_id).exists())

    async def test_event_date_is_optional_and_editable_by_author_only(self) -> None:
        status, _, first = await self.call(
            "POST", payload={"text": "older post", "event_date": "2024-02-29"}
        )
        self.assertEqual(status, 201)
        assert isinstance(first, dict)
        self.assertEqual(first["event_date"], "2024-02-29")

        status, _, second = await self.call("POST", payload={"text": "recent post"})
        self.assertEqual(status, 201)
        assert isinstance(second, dict)
        self.assertIsNone(second["event_date"])

        path = f"{POSTS}/{first['id']}"
        status, _, changed = await self.call(
            "PATCH",
            path,
            payload={"event_date": "2020-05-02", "text": "edited", "attachments": []},
        )
        self.assertEqual(status, 200)
        assert isinstance(changed, dict)
        self.assertEqual(changed["event_date"], "2020-05-02")
        status, _, retained = await self.call(
            "PATCH", path, payload={"text": "another edit"}
        )
        self.assertEqual(status, 200)
        assert isinstance(retained, dict)
        self.assertEqual(retained["event_date"], "2020-05-02")

        _, _, feed = await self.call("GET")
        assert isinstance(feed, dict)
        self.assertIsNone(retained.pop("album_id"))
        self.assertEqual(retained.pop("comment_ids"), [])
        self.assertEqual(feed["items"], [second, retained])
        self.assertEqual(
            (
                await self.call(
                    "PATCH", path, bearer="member", payload={"event_date": None}
                )
            )[0],
            403,
        )
        status, _, cleared = await self.call(
            "PATCH", path, payload={"event_date": None}
        )
        self.assertEqual(status, 200)
        assert isinstance(cleared, dict)
        self.assertIsNone(cleared["event_date"])
        self.assertEqual(cleared["created_at"], first["created_at"])

    async def test_event_date_rejects_invalid_values_and_cannot_replace_content(
        self,
    ) -> None:
        for value in (
            "2025-02-29",
            "20240229",
            "2024-W09-4",
            "2024-02-29T12:00:00",
            " 2024-03-01",
        ):
            with self.subTest(value=value):
                status, _, _ = await self.call(
                    "POST", payload={"text": "caption", "event_date": value}
                )
                self.assertEqual(status, 422)
        self.assertEqual(
            (await self.call("POST", payload={"event_date": "2024-03-01"}))[0], 422
        )

    async def test_pin_is_shared_but_only_prioritised_in_feed(self) -> None:
        _, _, first = await self.call("POST", payload={"text": "older"})
        _, _, second = await self.call(
            "POST", bearer="member", payload={"text": "newer"}
        )
        assert isinstance(first, dict) and isinstance(second, dict)
        path = f"{POSTS}/{first['id']}"
        pin = f"{path}/pin"
        enabled = {"enabled": True}
        disabled = {"enabled": False}
        self.assertEqual(
            (await self.call("PUT", pin, bearer=None, payload=enabled))[0], 401
        )
        self.assertEqual((await self.call("DELETE", pin))[0], 405)
        self.assertEqual((await self.call("PUT", pin))[0], 422)
        for payload in ({}, {"enabled": "false"}, {"enabled": 0}):
            self.assertEqual((await self.call("PUT", pin, payload=payload))[0], 422)
        for _ in range(2):
            status, headers, body = await self.call(
                "PUT", pin, bearer="member", payload=enabled
            )
            self.assertEqual((status, body), (204, None))
            self.assertEqual(headers[b"cache-control"], b"private, no-store")
        _, _, feed = await self.call("GET", f"{POSTS}?pin_first=true&limit=1")
        self.assertEqual(
            feed,
            {
                "items": [{**first, "pinned": True}],
                "limit": 1,
                "offset": 0,
                "next_offset": 1,
                "previous_offset": None,
            },
        )
        _, _, archive = await self.call("GET", f"{POSTS}?limit=1")
        self.assertEqual(
            archive,
            {
                "items": [dict(second, is_new=True)],
                "limit": 1,
                "offset": 0,
                "next_offset": 1,
                "previous_offset": None,
            },
        )
        for _ in range(2):
            self.assertEqual((await self.call("PUT", pin, payload=disabled))[0], 204)
        _, _, post = await self.call("GET", path)
        self.assertFalse(post["pinned"])
        self.assertEqual((await self.call("PUT", pin, payload=enabled))[0], 204)
        self.assertEqual((await self.call("DELETE", path))[0], 204)
        self.assertEqual((await self.call("PUT", pin, payload=enabled))[0], 404)

    async def test_feed_adds_related_data_only_for_posts_on_the_page(self) -> None:
        _, _, older = await self.call("POST", payload={"text": "older"})
        photo = await self.upload_photo(png())
        _, _, newer = await self.call(
            "POST", payload={"text": "newer", "attachments": photo_refs(photo)}
        )
        selected = UUID(newer["id"])
        comment = uuid4()
        album = Album(id=uuid4(), name="Семья")
        with (
            patch.object(
                self.service, "unread_comments", return_value={selected: comment}
            ) as unread,
            patch.object(
                self.memory_posts, "list_post_albums", return_value={selected: album}
            ) as albums,
        ):
            status, headers, page = await self.call("GET", f"{POSTS}?limit=1")
            self.assertEqual(status, 200)
            self.assertEqual(headers[b"cache-control"], b"private, no-store")
            self.assertEqual(page["next_offset"], 1)
            self.assertEqual(
                page["items"], [{**newer, "unread_comment_id": str(comment)}]
            )
            self.assertEqual(
                page["albums_by_post"],
                {newer["id"]: {"id": str(album.id), "name": album.name}},
            )
            unread.assert_awaited_once_with(
                [self.memory_posts.posts[selected]], self.accounts["owner"].id
            )
            albums.assert_awaited_once_with([selected])

            unread.reset_mock()
            albums.reset_mock()
            list_archive = AsyncMock(
                return_value=[
                    (self.memory_posts.posts[selected], False),
                    (self.memory_posts.posts[UUID(older["id"])], False),
                ]
            )
            self.upload_service.repo.list_archive = list_archive
            path = "/api/v1/photo-archive"
            self.assertEqual((await self.call("GET", path, bearer=None))[0], 401)
            status, headers, page = await self.call(
                "GET", f"{path}?month=2026-03&limit=1"
            )
            self.assertEqual(status, 200)
            self.assertEqual(headers[b"cache-control"], b"private, no-store")
            self.assertEqual(page["items"], [newer])
            self.assertEqual(page["next_offset"], 1)
            self.assertNotIn("albums_by_post", page)
            list_archive.assert_awaited_once_with(
                self.accounts["owner"].id, 2, 0, month="2026-03"
            )
            unread.assert_not_awaited()
            albums.assert_not_awaited()
            status, _, error = await self.call("GET", f"{path}?month=0000-03")
            self.assertEqual(status, 422)
            self.assertEqual(error["detail"], "Некорректный год фотоархива.")
            self.assertEqual(list_archive.await_count, 1)

    async def test_cursor_uses_stable_boundary_despite_insert_delete_and_new_pin(
        self,
    ) -> None:
        created_at = datetime.now(UTC) - timedelta(days=1)
        author = self.accounts["owner"].id
        pinned, older, second, first = (UUID(int=i) for i in range(1, 5))
        for post_id in (second, older, pinned, first):
            self.memory_posts.add(
                Post(
                    id=post_id,
                    author_id=author,
                    text=str(post_id),
                    created_at=created_at,
                    pinned=post_id == pinned,
                    photos=[],
                )
            )
        path = f"{POSTS}?pagination=cursor&limit=2"
        status, headers, data = await self.call("GET", path)
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        assert isinstance(data, dict)
        self.assertNotIn("offset", data)
        self.assertEqual(
            [item["id"] for item in data["items"]], [str(pinned), str(first)]
        )
        self.assertTrue(data["items"][0]["pinned"])
        self.assertIsInstance(data["next_cursor"], str)
        self.memory_posts.posts[first].deleted_at = datetime.now(UTC)
        self.memory_posts.posts[pinned].pinned = False
        self.memory_posts.posts[older].pinned = True
        self.memory_posts.add(
            Post(
                id=uuid4(),
                author_id=author,
                text="later",
                photos=[],
                pinned=False,
                created_at=datetime.now(UTC) + timedelta(seconds=1),
            )
        )
        status, _, page = await self.call("GET", f"{path}&cursor={data['next_cursor']}")
        self.assertEqual(status, 200)
        assert isinstance(page, dict)
        self.assertEqual(
            [item["id"] for item in page["items"]], [str(second), str(older)]
        )
        self.assertIsNone(page["next_cursor"])

    async def test_feed_rejects_bad_cursor_and_mixed_modes(self) -> None:
        for query in (
            "pagination=cursor&cursor=eyJ9",
            "pagination=cursor&cursor=a",
            "pagination=cursor&cursor=",
            "cursor=eyJ9",
            "pagination=cursor&offset=1",
        ):
            with self.subTest(query=query):
                self.assertEqual((await self.call("GET", f"{POSTS}?{query}"))[0], 422)
        self.repo.list_visible_cursor.assert_not_called()
        self.assertEqual(
            (await self.call("GET", f"{POSTS}?pagination=cursor", bearer=None))[0], 401
        )

    async def test_cleanup_retries_failed_file_deletion(self) -> None:
        key = uuid4()
        path = self.storage.path(key)
        path.mkdir()
        video_key = uuid4()
        video_path = self.storage.path(video_key)
        video_path.write_bytes(b"video")
        post = Post(
            id=uuid4(),
            author_id=self.accounts["owner"].id,
            photos=[PostPhoto(storage_key=key)],
            video_key=video_key,
        )
        self.memory_posts.add(post)
        url = f"{POSTS}/{post.id}"
        self.assertEqual((await self.call("DELETE", url))[0], 204)
        self.assertEqual((await self.call("GET", url, bearer="member"))[0], 404)
        self.assertIn(post.id, self.memory_posts.posts)
        self.assertFalse(video_path.exists())

        path.rmdir()
        self.assertEqual(await self.service.purge_deleted(), 1)
        self.repo.lock_pending_deletions.assert_awaited_once_with(50)
        self.assertNotIn(post.id, self.memory_posts.posts)

    async def test_post_deletion_is_final_and_removes_all_photo_files(self) -> None:
        refs = photo_refs(
            await self.upload_photo(png("red")),
            await self.upload_photo(png("blue")),
        )
        status, _, created = await self.call("POST", payload={"attachments": refs})
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        url = f"{POSTS}/{created['id']}"
        self.assertEqual((await self.call("DELETE", url, bearer="member"))[0], 403)
        self.assertEqual(len(list(self.root.iterdir())), 2)
        self.assertEqual((await self.call("DELETE", url))[0], 204)
        self.assertNotIn(UUID(created["id"]), self.memory_posts.posts)
        self.assertEqual(list(self.root.iterdir()), [])
        for token in ("owner", "member"):
            self.assertEqual((await self.call("GET", url, bearer=token))[0], 404)
            for photo in post_photos(created):
                self.assertEqual(
                    (await self.call("GET", photo["url"], bearer=token))[0], 404
                )
        self.assertEqual((await self.call("DELETE", url))[0], 404)
        self.assertEqual((await self.call("GET", "/api/v1/me/deleted-posts"))[0], 404)
        self.assertEqual((await self.call("POST", f"{url}/restore"))[0], 404)

    async def test_like_is_shared_replaceable_and_idempotent(self) -> None:
        status, _, created = await self.call("POST", payload={"text": "caption"})
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        url = f"{POSTS}/{created['id']}"
        target = f"/api/v1/likes/posts/{created['id']}"
        self.assertIsNone(created["like"])
        self.assertEqual(
            (await self.call("PUT", f"{url}/heart", bearer="member"))[0], 404
        )

        for method, data in (("PUT", {"type": "like"}), ("DELETE", None)):
            self.assertEqual(
                (await self.call(method, target, bearer=None, payload=data))[0], 401
            )
            self.assertEqual((await self.call(method, target, payload=data))[0], 403)

        self.assertEqual(
            (
                await self.call(
                    "PUT", target, bearer="member", payload={"type": "unsupported"}
                )
            )[0],
            422,
        )
        for like in ("like", "like", "laugh"):
            status, headers, body = await self.call(
                "PUT", target, bearer="member", payload={"type": like}
            )
            self.assertEqual((status, body), (204, None))
            self.assertEqual(headers.get(b"cache-control"), b"private, no-store")

        for bearer in ("owner", "member"):
            _, _, feed = await self.call("GET", bearer=bearer)
            assert isinstance(feed, dict)
            self.assertEqual(
                feed["items"], [dict(created, like="laugh", is_new=bearer == "member")]
            )
            self.assertEqual(
                (await self.call("GET", url, bearer=bearer))[2],
                dict(created, like="laugh", album_id=None, comment_ids=[]),
            )

        for _ in range(2):
            self.assertEqual(
                (await self.call("DELETE", target, bearer="member"))[0], 204
            )
        self.assertEqual(
            (await self.call("GET", url))[2],
            dict(created, album_id=None, comment_ids=[]),
        )

        self.assertEqual((await self.call("DELETE", url))[0], 204)
        for method, data in (("PUT", {"type": "sad"}), ("DELETE", None)):
            self.assertEqual(
                (await self.call(method, target, bearer="member", payload=data))[0], 404
            )

    async def test_feed_pagination_and_shared_access(self) -> None:
        self.assertEqual((await self.call("GET", bearer=None))[0], 401)
        self.assertEqual((await self.call("GET", bearer="bad"))[0], 401)
        status, _, first = await self.call("POST", payload={"text": "first"})
        self.assertEqual(status, 201)
        status, _, second = await self.call(
            "POST", bearer="member", payload={"text": "second"}
        )
        self.assertEqual(status, 201)
        assert isinstance(first, dict) and isinstance(second, dict)
        status, _, page = await self.call("GET", POSTS + "?limit=1", bearer="member")
        self.assertEqual(status, 200)
        self.assertEqual(
            page,
            {
                "items": [second],
                "limit": 1,
                "offset": 0,
                "next_offset": 1,
                "previous_offset": None,
            },
        )
        assert isinstance(page, dict)
        status, _, feed = await self.call(
            "GET", POSTS + f"?limit=1&offset={page['next_offset']}", bearer="member"
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            feed,
            {
                "items": [dict(first, is_new=True)],
                "limit": 1,
                "offset": 1,
                "next_offset": None,
                "previous_offset": 0,
            },
        )
        self.assertEqual((await self.call("GET", POSTS + "?limit=101"))[0], 422)
        self.assertEqual((await self.call("GET", POSTS + "?offset=-1"))[0], 422)
        self.assertEqual(
            (await self.call("GET", POSTS + "/" + second["id"]))[2],
            dict(second, album_id=None, comment_ids=[]),
        )

    async def test_edit_moves_keeps_and_replaces_photos_then_deletes(self) -> None:
        red, blue, green = png("red"), png("blue"), png("green")
        status, _, post = await self.call(
            "POST",
            payload={
                "text": "caption",
                "attachments": photo_refs(
                    await self.upload_photo(red), await self.upload_photo(blue)
                ),
            },
        )
        self.assertEqual(status, 201)
        assert isinstance(post, dict)
        self.assertEqual(
            set(post),
            {
                "id",
                "author_id",
                "text",
                "created_at",
                "event_date",
                "updated_at",
                "attachments",
                "like",
                "unread_comment_id",
                "is_favorite",
                "is_new",
                "pinned",
            },
        )
        url = POSTS + "/" + post["id"]
        first, second = post_photos(post)
        self.assertEqual(
            set(first), {"id", "position", "url", "sha256", "content_type"}
        )
        self.assertEqual((await self.call("GET", first["url"], bearer=None))[0], 401)
        status, headers, body = await self.call("GET", first["url"], bearer="member")
        self.assertEqual((status, body), (200, red))
        self.assertEqual(headers[b"content-type"], b"image/png")
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(
            (await self.call("PATCH", url, bearer="member", payload={"text": "x"}))[0],
            403,
        )
        self.assertEqual((await self.call("DELETE", url, bearer="member"))[0], 403)

        status, _, edited = await self.call(
            "PATCH",
            url,
            payload={
                "text": "",
                "attachments": photo_refs(second["id"], await self.upload_photo(green)),
            },
        )
        self.assertEqual(status, 200)
        assert isinstance(edited, dict)
        self.assertIsNone(edited["text"])
        self.assertIsNotNone(edited["updated_at"])
        self.assertEqual([photo["position"] for photo in post_photos(edited)], [1, 2])
        self.assertEqual(post_photos(edited)[0]["id"], second["id"])
        self.assertEqual((await self.call("GET", first["url"]))[0], 404)
        self.assertEqual(
            (await self.call("GET", post_photos(edited)[1]["url"]))[2], green
        )
        self.assertEqual(len(list(self.root.iterdir())), 2)

        status, _, body = await self.call("DELETE", url)
        self.assertEqual((status, body), (204, None))
        for bearer in ("owner", "member"):
            self.assertEqual((await self.call("GET", url, bearer=bearer))[0], 404)
            self.assertEqual(
                (await self.call("GET", second["url"], bearer=bearer))[0], 404
            )
            self.assertEqual(
                (await self.call("GET", bearer=bearer))[2],
                {
                    "items": [],
                    "limit": 20,
                    "offset": 0,
                    "next_offset": None,
                    "previous_offset": None,
                },
            )
        self.assertEqual(list(self.root.iterdir()), [])

    async def test_invalid_changes_leave_post_and_files_untouched(self) -> None:
        old_id = await self.upload_photo(png())
        status, _, original = await self.call(
            "POST", payload={"attachments": photo_refs(old_id)}
        )
        self.assertEqual(status, 201)
        url = f"{POSTS}/{original['id']}"
        for attachments, expected in (
            ([], 422),
            (photo_refs(uuid4()), 404),
            (photo_refs(old_id, old_id), 422),
        ):
            self.assertEqual(
                (await self.call("PATCH", url, payload={"attachments": attachments}))[
                    0
                ],
                expected,
            )
        self.assertEqual(
            (await self.call("GET", url))[2],
            dict(original, album_id=None, comment_ids=[]),
        )
        self.assertEqual(len(list(self.root.iterdir())), 1)
        status, _, edited = await self.call(
            "PATCH", url, payload={"text": "keep photo"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(post_photos(edited), post_photos(original))
        status, _, edited = await self.call("PATCH", url, payload={"attachments": []})
        self.assertEqual(status, 200)
        self.assertEqual((edited["text"], post_photos(edited)), ("keep photo", []))

    async def test_album_is_read_and_updated_through_post(self) -> None:
        status, _, post = await self.call("POST", payload={"text": "old"})
        self.assertEqual(status, 201)
        post_id, album_id = UUID(post["id"]), uuid4()
        path = f"{POSTS}/{post_id}"
        assigned = None

        async def set_assignment(_post_id, value):
            nonlocal assigned
            assigned = value

        self.album_repo.get_assignment.side_effect = lambda _: (
            SimpleNamespace(album_id=assigned) if assigned else None
        )
        self.album_repo.assign.side_effect = set_assignment
        self.album_repo.lock.return_value = SimpleNamespace(id=album_id)
        self.assertEqual((await self.call("GET", f"{path}/album"))[0], 404)
        self.assertEqual(
            (await self.call("PUT", f"{path}/album", payload={"album_id": None}))[0],
            404,
        )
        self.assertEqual(
            (await self.call("PATCH", path, payload={"album_id": "invalid"}))[0], 422
        )
        self.assertEqual(
            (
                await self.call(
                    "PATCH", path, bearer="member", payload={"album_id": str(album_id)}
                )
            )[0],
            403,
        )
        self.album_repo.assign.assert_not_awaited()

        status, _, edited = await self.call(
            "PATCH", path, payload={"album_id": str(album_id)}
        )
        self.assertEqual(
            (status, edited["album_id"], edited["updated_at"]),
            (200, str(album_id), None),
        )
        self.album_repo.assign.assert_awaited_once_with(post_id, album_id)
        status, _, current = await self.call("GET", path, bearer="member")
        self.assertEqual((status, current["album_id"]), (200, str(album_id)))

        self.album_repo.lock.return_value = None
        status, _, _ = await self.call(
            "PATCH", path, payload={"text": "not saved", "album_id": str(uuid4())}
        )
        self.assertEqual(status, 404)
        status, _, current = await self.call("GET", path)
        self.assertEqual(
            (status, current["text"], current["album_id"]), (200, "old", str(album_id))
        )

        status, _, edited = await self.call("PATCH", path, payload={"text": "new"})
        self.assertEqual((status, edited["album_id"]), (200, str(album_id)))
        self.album_repo.assign.assert_awaited_once_with(post_id, album_id)
        status, _, edited = await self.call("PATCH", path, payload={"album_id": None})
        self.assertEqual(
            (status, edited["album_id"], edited["text"]), (200, None, "new")
        )
        self.album_repo.assign.assert_awaited_with(post_id, None)

    async def test_post_writes_reject_legacy_json_and_multipart(self) -> None:
        status, _, post = await self.call("POST", payload={"text": "caption"})
        self.assertEqual(status, 201)
        for method, path in (("POST", POSTS), ("PATCH", f"{POSTS}/{post['id']}")):
            for legacy in (
                {"photos": []},
                {"photo_ids": []},
                {"video_id": None},
                {"photo_order": []},
                {"remove_video": True},
            ):
                self.assertEqual(
                    (
                        await self.call(
                            method, path, payload={"text": "legacy", **legacy}
                        )
                    )[0],
                    422,
                )
            self.assertEqual(
                (
                    await self.call(
                        method, path, form=[("text", "legacy"), ("photos", png())]
                    )
                )[0],
                415,
            )
        self.assertEqual((await self.call("POST", payload={"text": "   "}))[0], 422)
        self.assertEqual(
            (
                await self.call(
                    "POST",
                    payload={"attachments": photo_refs(*[uuid4() for _ in range(11)])},
                )
            )[0],
            422,
        )
        self.assertEqual(list(self.root.iterdir()), [])

    async def test_attachment_schema_errors_keep_api_response(self) -> None:
        status, _, created = await self.call("POST", payload={"text": "original"})
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        photo_id = uuid4()
        for model, method, path in (
            (PostCreate, "POST", POSTS),
            (PostEdit, "PATCH", f"{POSTS}/{created['id']}"),
        ):
            for refs in (
                photo_refs(photo_id, photo_id),
                photo_refs(*[uuid4() for _ in range(11)]),
                [{"type": "video", "id": str(uuid4())} for _ in range(2)],
            ):
                with self.assertRaises(ValidationError):
                    model.model_validate({"attachments": refs})
                status, _, data = await self.call(
                    method, path, payload={"attachments": refs}
                )
                self.assertEqual(
                    (status, data),
                    (422, {"detail": "Не больше 10 разных фото и одного видео."}),
                )
        self.assertEqual(len(self.memory_posts.posts), 1)
        self.assertEqual(self.memory_posts.posts[UUID(created["id"])].text, "original")
        self.assertNotIn("attachments", PostEdit().model_fields_set)
        self.assertIn("attachments", PostEdit(attachments=[]).model_fields_set)

    async def test_post_json_errors_and_body_limit(self) -> None:
        status, _, post = await self.call("POST", payload={"text": "original"})
        self.assertEqual(status, 201)
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as client:
            for method, path in (("POST", POSTS), ("PATCH", f"{POSTS}/{post['id']}")):
                headers = {
                    "authorization": "Bearer owner",
                    "content-type": "application/json",
                }
                for body, content_type, expected in (
                    (b'{"text":"wrong media"}', "text/plain", 415),
                    (b"{", "application/vendor+json", 415),
                    (b"{", "application/json", 422),
                    (b"", "application/json", 422),
                    (b'{"text":"\xff"}', "application/json", 422),
                    (b'{"text":123}', "application/json", 422),
                    (b'{"event_date":0}', "application/json", 422),
                    (b'{"event_date":"2026-03-16T00:00:00"}', "application/json", 422),
                    (b'{"event_date":"20260316"}', "application/json", 422),
                    (b'{"event_date":"2026-02-29"}', "application/json", 422),
                ):
                    with self.subTest(
                        method=method, body=body, content_type=content_type
                    ):
                        response = await client.request(
                            method,
                            path,
                            content=body,
                            headers={**headers, "content-type": content_type},
                        )
                        self.assertEqual(response.status_code, expected)
                        self.assertIsInstance(response.json()["detail"], str)
                        self.assertEqual(
                            response.headers["cache-control"], "private, no-store"
                        )

                self.assertEqual(
                    len(self.memory_posts.posts), 1 if method == "POST" else 2
                )
                self.assertEqual(
                    self.memory_posts.posts[UUID(post["id"])].text, "original"
                )
                unauthorized = await client.request(
                    method, path, json={"text": "valid"}
                )
                self.assertEqual(unauthorized.status_code, 401)

                body = b'{"text":"valid","event_date":"2026-03-16"}'
                edge = body.ljust(64 * 1024, b" ")

                async def chunks():
                    yield edge
                    yield b" "

                oversized = await client.request(
                    method, path, headers=headers, content=chunks()
                )
                self.assertEqual(oversized.status_code, 413)
                self.assertNotIn("content-length", oversized.request.headers)
                allowed = await client.request(
                    method,
                    path,
                    content=edge,
                    headers={
                        **headers,
                        "content-type": "application/json; charset=utf-8",
                    },
                )
                self.assertEqual(allowed.status_code, 201 if method == "POST" else 200)
                self.assertEqual(allowed.json()["event_date"], "2026-03-16")

    async def test_feed_and_detail_return_favorites_per_reader(self) -> None:
        status, _, created = await self.call("POST", payload={"text": "Post"})
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        post_id = UUID(created["id"])
        self.memory_posts.saved[self.accounts["owner"].id] = {post_id}
        for bearer, expected in (("owner", True), ("member", False)):
            for path in (POSTS, f"{POSTS}?pagination=cursor", f"{POSTS}/{post_id}"):
                status, _, data = await self.call("GET", path, bearer=bearer)
                self.assertEqual(status, 200)
                assert isinstance(data, dict)
                post = data["items"][0] if "items" in data else data
                self.assertIs(post["is_favorite"], expected)

    async def test_comment_ids_are_returned_only_for_post_details(self) -> None:
        status, _, created = await self.call("POST", payload={"text": "Post"})
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        self.assertNotIn("comment_ids", created)
        post_id = UUID(created["id"])
        path = f"{POSTS}/{post_id}"
        ids = [uuid4(), uuid4()]
        self.comments_repo.list_ids.return_value = ids

        status, _, feed = await self.call("GET")
        self.assertEqual(status, 200)
        assert isinstance(feed, dict)
        self.assertNotIn("comment_ids", feed["items"][0])
        self.comments_repo.list_ids.assert_not_awaited()

        for method, payload in (("GET", None), ("PATCH", {"text": "Edited"})):
            status, _, detail = await self.call(method, path, payload=payload)
            self.assertEqual(status, 200)
            assert isinstance(detail, dict)
            self.assertEqual(detail["comment_ids"], [str(item) for item in ids])
        self.assertEqual(self.comments_repo.list_ids.await_count, 2)
        self.comments_repo.list_ids.assert_awaited_with(post_id)

    def test_post_openapi_uses_declared_json_models(self) -> None:
        spec = app.openapi()
        for method, path, model in (
            ("post", POSTS, "PostCreate"),
            ("patch", POSTS + "/{post_id}", "PostEdit"),
        ):
            body = spec["paths"][path][method]["requestBody"]
            self.assertTrue(body["required"])
            self.assertEqual(set(body["content"]), {"application/json"})
            self.assertEqual(
                body["content"]["application/json"]["schema"]["$ref"],
                f"#/components/schemas/{model}",
            )
            schema = spec["components"]["schemas"][model]
            self.assertFalse(schema["additionalProperties"])
            expected = {"text", "event_date", "attachments"}
            if method == "patch":
                expected.add("album_id")
            self.assertEqual(set(schema["properties"]), expected)

    async def test_photo_size_error_is_413_and_ten_photos_are_allowed(self) -> None:
        file = png()
        with patch("app.infrastructure.photos.storage.MAX_PHOTO_BYTES", len(file) - 1):
            status, _, _ = await self.call(
                "POST", "/api/v1/photos", form=[("file", file)]
            )
            self.assertEqual(status, 413)
        self.assertEqual(list(self.root.iterdir()), [])
        status, _, created = await self.call(
            "POST",
            payload={
                "attachments": photo_refs(
                    *[await self.upload_photo(file) for _ in range(10)]
                )
            },
        )
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        self.assertEqual(
            [photo["position"] for photo in post_photos(created)], list(range(1, 11))
        )
