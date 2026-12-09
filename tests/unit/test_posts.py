import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

from app.api.dependencies import get_auth_service, get_posts_service
from app.infrastructure.photo_storage import PhotoStorage
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.posts import PostsRepository
from app.services.posts import PostsService
from main import app
from tests.http_helpers import png, request

POSTS = "/api/v1/posts"


class MemoryPosts:
    def __init__(self) -> None:
        self.posts = {}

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

    async def unread_comments(self, post_ids, reader_id):
        return {}

    async def list_deleted(self, author_id, cutoff):
        posts = [
            post
            for post in self.posts.values()
            if post.author_id == author_id
            and post.deleted_at is not None
            and post.deleted_at > cutoff
        ]
        return sorted(posts, key=lambda post: (post.deleted_at, post.id), reverse=True)

    async def get_for_update(self, post_id):
        return self.posts.get(post_id)

    async def get_visible(self, post_id):
        post = self.posts.get(post_id)
        return post if post is not None and post.deleted_at is None else None

    async def get_visible_photo(self, post_id, photo_id):
        post = await self.get_visible(post_id)
        return (
            next((photo for photo in post.photos if photo.id == photo_id), None)
            if post
            else None
        )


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
            "owner": SimpleNamespace(id=uuid4()),
            "member": SimpleNamespace(id=uuid4()),
        }
        self.auth.current_account.side_effect = self.accounts.get
        self.memory_posts = MemoryPosts()
        self.repo = Mock(spec_set=PostsRepository, wraps=self.memory_posts)
        self.service = PostsService(self.repo, PhotoStorage(self.root), transaction)
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_posts_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)

    async def call(self, method, path=POSTS, *, bearer: str | None = "owner", **kwargs):
        return await request(app, method, path, bearer=bearer, **kwargs)

    @patch("app.infrastructure.video_storage._probe", return_value=1250)
    async def test_video_is_private_seekable_and_restored(self, _probe: Mock) -> None:
        mp4 = b"\0\0\0\x14ftypisom\0\0\0\0mp42"
        status, _, created = await self.call("POST", form=[("video", mp4)])
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        video = created["video"]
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

        remove = [("remove_video", "true")]
        self.assertEqual(
            (await self.call("PATCH", post, bearer="member", form=remove))[0], 403
        )
        self.assertEqual((await self.call("PATCH", post, form=remove))[0], 422)
        self.assertEqual((await self.call("DELETE", post))[0], 204)
        self.assertEqual((await self.call("GET", url, bearer="member"))[0], 404)
        status, _, restored = await self.call("POST", f"{post}/restore")
        self.assertEqual(status, 200)
        assert isinstance(restored, dict)
        self.assertEqual(restored["video"], video)
        self.assertEqual((await self.call("GET", url, bearer="member"))[2], mp4)
        self.assertEqual(
            (await self.call("PATCH", post, form=[("text", "kept")]))[0], 200
        )

        status, _, replaced = await self.call("PATCH", post, form=[("video", mp4)])
        self.assertEqual(status, 200)
        assert isinstance(replaced, dict)
        self.assertNotEqual(replaced["video"]["id"], video["id"])
        self.assertEqual((await self.call("GET", url))[0], 404)
        self.assertFalse((self.root / UUID(video["id"]).hex).exists())
        self.assertEqual((await self.call("PATCH", post, form=remove))[0], 200)
        self.assertEqual((await self.call("GET", replaced["video"]["url"]))[0], 404)
        self.assertEqual(list(self.root.iterdir()), [])

    async def test_invalid_video_cleans_up_prepared_photos(self) -> None:
        status, _, _ = await self.call(
            "POST", form=[("photos", png()), ("video", png())]
        )
        self.assertEqual(status, 415)
        self.assertEqual(list(self.root.iterdir()), [])

    async def test_event_date_is_optional_and_editable_by_author_only(self) -> None:
        status, _, first = await self.call(
            "POST", form=[("text", "older post"), ("event_date", "2024-02-29")]
        )
        self.assertEqual(status, 201)
        assert isinstance(first, dict)
        self.assertEqual(first["event_date"], "2024-02-29")

        status, _, second = await self.call("POST", form=[("text", "recent post")])
        self.assertEqual(status, 201)
        assert isinstance(second, dict)
        self.assertIsNone(second["event_date"])

        path = f"{POSTS}/{first['id']}"
        status, _, changed = await self.call(
            "PATCH",
            path,
            form=[
                ("event_date", "2020-05-02"),
                ("text", "edited"),
                ("photo_order", "[]"),
            ],
        )
        self.assertEqual(status, 200)
        assert isinstance(changed, dict)
        self.assertEqual(changed["event_date"], "2020-05-02")
        status, _, retained = await self.call(
            "PATCH", path, form=[("text", "another edit")]
        )
        self.assertEqual(status, 200)
        assert isinstance(retained, dict)
        self.assertEqual(retained["event_date"], "2020-05-02")

        _, _, feed = await self.call("GET")
        assert isinstance(feed, dict)
        self.assertEqual(feed["items"], [second, retained])
        self.assertEqual(
            (
                await self.call(
                    "PATCH", path, bearer="member", form=[("event_date", "")]
                )
            )[0],
            403,
        )
        status, _, cleared = await self.call("PATCH", path, form=[("event_date", "")])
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
                    "POST", form=[("text", "caption"), ("event_date", value)]
                )
                self.assertEqual(status, 422)
        for form in (
            [("event_date", "2024-03-01")],
            [("event_date", "2024-03-01"), ("event_date", "2024-03-02")],
        ):
            self.assertEqual((await self.call("POST", form=form))[0], 422)

    async def test_pin_is_shared_but_only_prioritised_in_feed(self) -> None:
        _, _, first = await self.call("POST", form=[("text", "older")])
        _, _, second = await self.call(
            "POST", bearer="member", form=[("text", "newer")]
        )
        assert isinstance(first, dict) and isinstance(second, dict)
        path = f"{POSTS}/{first['id']}"
        pin = f"{path}/pin"
        self.assertEqual((await self.call("PUT", pin, bearer=None))[0], 401)
        self.assertEqual((await self.call("PUT", pin, bearer="member"))[0], 204)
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
                "items": [second],
                "limit": 1,
                "offset": 0,
                "next_offset": 1,
                "previous_offset": None,
            },
        )
        self.assertEqual((await self.call("DELETE", path))[0], 204)
        self.assertEqual((await self.call("PUT", pin))[0], 404)
        status, _, restored = await self.call("POST", f"{path}/restore")
        self.assertEqual(status, 200)
        assert isinstance(restored, dict)
        self.assertFalse(restored["pinned"])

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
            "pagination=cursor&archive=true",
        ):
            with self.subTest(query=query):
                self.assertEqual((await self.call("GET", f"{POSTS}?{query}"))[0], 422)
        self.repo.list_visible_cursor.assert_not_called()
        self.assertEqual(
            (await self.call("GET", f"{POSTS}?pagination=cursor", bearer=None))[0], 401
        )

    async def test_cleanup_retries_failed_file_deletion(self) -> None:
        key = uuid4()
        path = self.service.storage.path(key)
        path.mkdir()
        video_key = uuid4()
        video_path = self.service.storage.path(video_key)
        video_path.write_bytes(b"video")
        post = Post(
            id=uuid4(), photos=[PostPhoto(storage_key=key)], video_key=video_key
        )
        repo = Mock(spec_set=PostsRepository)
        repo.lock_expired.return_value = [post]
        cleanup = PostsService(repo, self.service.storage, transaction)
        now = datetime.now(UTC)

        with patch("app.services.posts.datetime") as clock:
            clock.now.return_value = now
            self.assertEqual(await cleanup.purge_expired(), 0)
            repo.lock_expired.assert_awaited_once_with(now - timedelta(days=7), 50)
            repo.remove.assert_not_awaited()
        self.assertFalse(video_path.exists())

        path.rmdir()
        self.assertEqual(await cleanup.purge_expired(), 1)
        repo.remove.assert_awaited_once_with(post)

    async def test_restore_keeps_remaining_photo_order_and_visibility(self) -> None:
        trash = "/api/v1/me/deleted-posts"
        status, _, created = await self.call(
            "POST",
            form=[
                ("photos", png("red")),
                ("photos", png("blue")),
                ("photos", png("green")),
            ],
        )
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        url = f"{POSTS}/{created['id']}"
        removed, second, third = created["photos"]
        status, _, edited = await self.call(
            "PATCH",
            url,
            form=[
                ("photo_order", json.dumps([{"id": third["id"]}, {"id": second["id"]}]))
            ],
        )
        self.assertEqual(status, 200)
        assert isinstance(edited, dict)
        self.assertEqual((await self.call("POST", f"{url}/restore"))[0], 409)
        self.assertEqual((await self.call("DELETE", url))[0], 204)
        self.assertEqual((await self.call("GET", trash, bearer=None))[0], 401)
        self.assertEqual(
            (await self.call("POST", f"{url}/restore", bearer=None))[0], 401
        )
        self.assertEqual(
            (await self.call("GET", trash, bearer="member"))[2], {"items": []}
        )
        self.assertEqual(
            (await self.call("POST", f"{url}/restore", bearer="member"))[0], 404
        )

        status, headers, deleted = await self.call("GET", trash)
        self.assertEqual(status, 200)
        self.assertEqual(headers.get(b"cache-control"), b"private, no-store")
        assert isinstance(deleted, dict)
        (item,) = deleted["items"]
        self.assertEqual(
            set(item), {"id", "text", "deleted_at", "restore_until", "photo_count"}
        )
        self.assertEqual((item["id"], item["photo_count"]), (created["id"], 2))
        self.assertEqual(
            datetime.fromisoformat(item["restore_until"])
            - datetime.fromisoformat(item["deleted_at"]),
            timedelta(days=7),
        )
        self.assertEqual((await self.call("GET", second["url"]))[0], 404)
        status, _, restored = await self.call("POST", f"{url}/restore")
        self.assertEqual((status, restored), (200, edited))
        self.assertEqual(
            [photo["id"] for photo in edited["photos"]], [third["id"], second["id"]]
        )
        self.assertEqual(
            (await self.call("GET", second["url"], bearer="member"))[2], png("blue")
        )
        self.assertEqual((await self.call("GET", removed["url"]))[0], 404)
        self.assertEqual((await self.call("GET", trash))[2], {"items": []})

    async def test_restore_deadline_is_exclusive_and_private(self) -> None:
        status, _, created = await self.call("POST", form=[("text", "archived")])
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        post_id = UUID(created["id"])
        post = self.memory_posts.posts[post_id]
        now = datetime.now(UTC)
        trash = "/api/v1/me/deleted-posts"
        restore = f"{POSTS}/{post_id}/restore"
        with patch("app.services.posts.datetime") as clock:
            clock.now.return_value = now
            post.deleted_at = now - timedelta(days=7) + timedelta(microseconds=1)
            _, _, data = await self.call("GET", trash)
            assert isinstance(data, dict)
            self.assertEqual(len(data["items"]), 1)

            post.deleted_at = now - timedelta(days=7)
            self.assertEqual((await self.call("GET", trash))[2], {"items": []})
            self.assertEqual(
                (await self.call("POST", restore, bearer="member"))[0], 404
            )
            self.assertEqual((await self.call("POST", restore))[0], 410)
            self.assertIsNotNone(post.deleted_at)
            del self.memory_posts.posts[post_id]
            self.assertEqual((await self.call("POST", restore))[0], 404)

    async def test_heart_is_shared_private_idempotent_and_restored(self) -> None:
        status, _, created = await self.call("POST", form=[("text", "caption")])
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        url = f"{POSTS}/{created['id']}"
        heart = f"{url}/heart"
        self.assertIs(created["hearted"], False)

        for method in ("PUT", "DELETE"):
            self.assertEqual((await self.call(method, heart, bearer=None))[0], 401)
            self.assertEqual((await self.call(method, heart))[0], 403)

        for _ in range(2):
            status, headers, body = await self.call("PUT", heart, bearer="member")
            self.assertEqual((status, body), (204, None))
            self.assertEqual(headers.get(b"cache-control"), b"private, no-store")

        for bearer in ("owner", "member"):
            _, _, feed = await self.call("GET", bearer=bearer)
            assert isinstance(feed, dict)
            self.assertEqual(feed["items"], [dict(created, hearted=True)])
            self.assertEqual(
                (await self.call("GET", url, bearer=bearer))[2],
                dict(created, hearted=True),
            )

        self.assertEqual((await self.call("DELETE", url))[0], 204)
        for method in ("PUT", "DELETE"):
            self.assertEqual((await self.call(method, heart, bearer="member"))[0], 404)
        _, _, restored = await self.call("POST", f"{url}/restore")
        self.assertEqual(restored, dict(created, hearted=True))
        for _ in range(2):
            self.assertEqual(
                (await self.call("DELETE", heart, bearer="member"))[0], 204
            )
        self.assertEqual((await self.call("GET", url))[2], created)

    async def test_feed_pagination_and_shared_access(self) -> None:
        self.assertEqual((await self.call("GET", bearer=None))[0], 401)
        self.assertEqual((await self.call("GET", bearer="bad"))[0], 401)
        status, _, first = await self.call("POST", form=[("text", "first")])
        self.assertEqual(status, 201)
        status, _, second = await self.call(
            "POST", bearer="member", form=[("text", "second")]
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
                "items": [first],
                "limit": 1,
                "offset": 1,
                "next_offset": None,
                "previous_offset": 0,
            },
        )
        self.assertEqual((await self.call("GET", POSTS + "?limit=101"))[0], 422)
        self.assertEqual((await self.call("GET", POSTS + "?offset=-1"))[0], 422)
        self.assertEqual(
            (await self.call("GET", POSTS + "/" + second["id"]))[2], second
        )

    async def test_edit_moves_keeps_and_replaces_photos_then_soft_deletes(self) -> None:
        red, blue, green = png("red"), png("blue"), png("green")
        status, _, post = await self.call(
            "POST", form=[("text", "caption"), ("photos", red), ("photos", blue)]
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
                "video",
                "photos",
                "hearted",
                "unread_comment_id",
                "pinned",
            },
        )
        url = POSTS + "/" + post["id"]
        first, second = post["photos"]
        self.assertEqual(
            set(first), {"id", "position", "url", "sha256", "content_type"}
        )
        self.assertEqual((await self.call("GET", first["url"], bearer=None))[0], 401)
        status, headers, body = await self.call("GET", first["url"], bearer="member")
        self.assertEqual((status, body), (200, red))
        self.assertEqual(headers[b"content-type"], b"image/png")
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(
            (await self.call("PATCH", url, bearer="member", form=[("text", "x")]))[0],
            403,
        )
        self.assertEqual((await self.call("DELETE", url, bearer="member"))[0], 403)

        status, _, edited = await self.call(
            "PATCH",
            url,
            form=[
                ("text", ""),
                ("photo_order", json.dumps([{"id": second["id"]}, {"upload": 0}])),
                ("photos", green),
            ],
        )
        self.assertEqual(status, 200)
        assert isinstance(edited, dict)
        self.assertIsNone(edited["text"])
        self.assertIsNotNone(edited["updated_at"])
        self.assertEqual([photo["position"] for photo in edited["photos"]], [1, 2])
        self.assertEqual(edited["photos"][0]["id"], second["id"])
        self.assertEqual((await self.call("GET", first["url"]))[0], 404)
        self.assertEqual((await self.call("GET", edited["photos"][1]["url"]))[2], green)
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
        self.assertEqual(len(list(self.root.iterdir())), 2)

    async def test_invalid_changes_leave_post_and_files_untouched(self) -> None:
        file = png()
        status, _, original = await self.call("POST", form=[("photos", file)])
        self.assertEqual(status, 201)
        assert isinstance(original, dict)
        url = POSTS + "/" + original["id"]
        old_id = original["photos"][0]["id"]
        for order, uploads in (
            ([], []),
            ([{"id": str(uuid4())}], []),
            ([{"id": old_id}, {"id": old_id}], []),
            ([{"upload": 0}, {"upload": 0}], [file]),
            ([{"upload": True}], [file]),
            ([{"upload": 1}], [file]),
            ([{"id": old_id}], [file]),
        ):
            with self.subTest(order=order):
                form = [
                    ("photo_order", json.dumps(order)),
                    *[("photos", p) for p in uploads],
                ]
                self.assertEqual((await self.call("PATCH", url, form=form))[0], 422)
        self.assertEqual(
            (await self.call("PATCH", url, form=[("photos", file)]))[0], 422
        )
        self.assertEqual(
            (
                await self.call(
                    "PATCH",
                    url,
                    form=[
                        ("photo_order", '[{"upload":0},{"upload":1}]'),
                        ("photos", file),
                        ("photos", b"not an image"),
                    ],
                )
            )[0],
            415,
        )
        self.assertEqual((await self.call("GET", url))[2], original)
        self.assertEqual(len(list(self.root.iterdir())), 1)
        status, _, edited = await self.call("PATCH", url, form=[("text", "keep photo")])
        self.assertEqual(status, 200)
        assert isinstance(edited, dict)
        self.assertEqual(edited["photos"], original["photos"])
        status, _, edited = await self.call("PATCH", url, form=[("photo_order", "[]")])
        self.assertEqual(status, 200)
        assert isinstance(edited, dict)
        self.assertEqual((edited["text"], edited["photos"]), ("keep photo", []))

    async def test_create_rejects_bad_uploads_and_empty_multipart(self) -> None:
        self.assertEqual(
            (await self.call("POST", payload={"text": "not multipart"}))[0], 422
        )
        self.assertEqual((await self.call("POST", form=[("text", "   ")]))[0], 422)
        self.assertEqual(
            (await self.call("POST", form=[("photos", png()[:35])]))[0], 415
        )
        self.assertEqual(
            (await self.call("POST", form=[("photos", png())] * 11))[0], 422
        )
        self.assertEqual(list(self.root.iterdir()), [])

    async def test_photo_size_error_is_413_and_ten_photos_are_allowed(self) -> None:
        file = png()
        with patch("app.infrastructure.photo_storage.MAX_PHOTO_BYTES", len(file) - 1):
            status, _, _ = await self.call("POST", form=[("photos", file)])
            self.assertEqual(status, 413)
        self.assertEqual(list(self.root.iterdir()), [])
        status, _, created = await self.call("POST", form=[("photos", file)] * 10)
        self.assertEqual(status, 201)
        assert isinstance(created, dict)
        self.assertEqual(
            [photo["position"] for photo in created["photos"]], list(range(1, 11))
        )
