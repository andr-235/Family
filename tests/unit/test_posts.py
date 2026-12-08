import json
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from app.api.dependencies import get_auth_service, get_posts_service
from app.infrastructure.photo_storage import PhotoStorage
from app.models.post import Post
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

    async def list_visible(self, limit, offset):
        posts = [post for post in self.posts.values() if post.deleted_at is None]
        posts.sort(key=lambda post: (post.created_at, post.id), reverse=True)
        return posts[offset : offset + limit]

    async def get_visible(self, post_id, *, lock=False):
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
        self.repo = Mock(spec_set=PostsRepository, wraps=MemoryPosts())
        self.service = PostsService(self.repo, PhotoStorage(self.root), transaction)
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_posts_service] = lambda: self.service
        self.addCleanup(app.dependency_overrides.clear)

    async def call(self, method, path=POSTS, *, bearer: str | None = "owner", **kwargs):
        return await request(app, method, path, bearer=bearer, **kwargs)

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
        status, _, feed = await self.call(
            "GET", POSTS + "?limit=1&offset=1", bearer="member"
        )
        self.assertEqual(status, 200)
        self.assertEqual(feed, {"items": [first], "limit": 1, "offset": 1})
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
            set(post), {"id", "author_id", "text", "created_at", "updated_at", "photos"}
        )
        url = POSTS + "/" + post["id"]
        first, second = post["photos"]
        self.assertEqual(set(first), {"id", "position", "url"})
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
                {"items": [], "limit": 20, "offset": 0},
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
