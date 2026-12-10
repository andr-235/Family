from contextlib import asynccontextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, call
from uuid import UUID, uuid4

from app.infrastructure.http.dependencies import (
    get_albums_service,
    get_auth_service,
)
from app.models.post import Post
from app.repositories.albums import AlbumsRepository
from app.repositories.posts import PostsRepository
from app.services.albums import AlbumCoverView, AlbumListView, AlbumsService
from app.services.errors import (
    AlbumCoverUnavailableError,
    AlbumNotFoundError,
)
from app.services.post_views import PostsPage
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def transaction():
    yield


class AlbumsTest(IsolatedAsyncioTestCase):
    async def test_list_prepares_cover_and_omits_incomplete_pairs(self) -> None:
        repo = Mock(spec_set=AlbumsRepository)
        album = SimpleNamespace(id=uuid4(), name="Поездка")
        empty = SimpleNamespace(id=uuid4(), name="Пустой")
        post_id, photo_id = uuid4(), uuid4()
        repo.list.return_value = [(album, post_id, photo_id), (empty, None, photo_id)]
        service = AlbumsService(repo, transaction, Mock(spec_set=PostsRepository))

        self.assertEqual(
            await service.list(),
            [
                AlbumListView(album.id, album.name, AlbumCoverView(post_id, photo_id)),
                AlbumListView(empty.id, empty.name, None),
            ],
        )

    async def test_album_posts_validate_offset_and_limit(
        self,
    ) -> None:
        auth, albums = AsyncMock(), AsyncMock()
        author_id, album_id = uuid4(), uuid4()
        auth.current_account.return_value = SimpleNamespace(id=author_id, role="member")
        albums.posts_page.return_value = PostsPage([], limit=100, offset=4)
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_albums_service] = lambda: albums
        self.addCleanup(app.dependency_overrides.clear)
        url = f"/api/v1/albums/{album_id}/posts"
        for query in ("limit=0", "limit=101", "offset=-1"):
            response = await request(app, "GET", f"{url}?{query}", bearer="session")
            self.assertEqual(response[0], 422)
        status, _, page = await request(
            app, "GET", f"{url}?limit=100&offset=4", bearer="session"
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            page,
            {
                "items": [],
                "limit": 100,
                "offset": 4,
                "previous_offset": 0,
                "next_offset": None,
            },
        )
        albums.posts_page.assert_awaited_once_with(
            album_id, author_id, limit=100, offset=4
        )

    async def test_album_posts_page_fetches_unread_for_displayed_posts_only(
        self,
    ) -> None:
        auth = AsyncMock()
        repo = Mock(spec_set=AlbumsRepository)
        posts = Mock(spec_set=PostsRepository)
        album_id, reader_id, author_id, comment_id = (uuid4() for _ in range(4))
        auth.current_account.return_value = SimpleNamespace(id=reader_id, role="member")
        first, extra = [
            Post(
                id=uuid4(), author_id=author_id, text=text, created_at=datetime.now(UTC)
            )
            for text in ("visible", "extra")
        ]
        repo.exists.side_effect = lambda value: value == album_id
        repo.list_posts.side_effect = lambda value, limit, offset: (
            [first, extra] if value == album_id else []
        )
        posts.unread_comments.return_value = {first.id: comment_id}
        posts.favorite_ids.return_value = {first.id}
        service = AlbumsService(repo, transaction, posts)
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_albums_service] = lambda: service
        self.addCleanup(app.dependency_overrides.clear)
        path = f"/api/v1/albums/{album_id}/posts?limit=1&offset=2"

        status, _, page = await request(app, "GET", path, bearer="session")
        self.assertEqual(status, 200)
        self.assertEqual(
            (page["limit"], page["offset"], page["next_offset"]), (1, 2, 3)
        )
        self.assertEqual(
            [(item["id"], item["unread_comment_id"]) for item in page["items"]],
            [(str(first.id), str(comment_id))],
        )
        repo.list_posts.assert_awaited_once_with(album_id, 2, 2)
        posts.unread_comments.assert_awaited_once_with([first.id], reader_id)
        posts.favorite_ids.assert_awaited_once_with([first.id], reader_id)
        self.assertIs(page["items"][0]["is_favorite"], True)

        repo.exists.side_effect = lambda value: False
        self.assertEqual((await request(app, "GET", path, bearer="session"))[0], 404)
        self.assertEqual(repo.list_posts.await_count, 1)
        self.assertEqual(posts.unread_comments.await_count, 1)

    async def test_album_routes_validate_input_and_require_session(self) -> None:
        auth, albums = AsyncMock(), AsyncMock()
        author_id, album_id, post_id = (uuid4() for _ in range(3))
        auth.current_account.return_value = SimpleNamespace(id=author_id, role="member")
        albums.create.return_value = SimpleNamespace(
            id=album_id, name="Поездка", cover_photo_id=uuid4()
        )
        photo_id = uuid4()
        albums.list.return_value = [
            AlbumListView(album_id, "Поездка", AlbumCoverView(post_id, photo_id))
        ]
        albums.posts_page.return_value = PostsPage([], limit=20, offset=0)
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_albums_service] = lambda: albums
        self.addCleanup(app.dependency_overrides.clear)
        albums_url = "/api/v1/albums"
        album_url = f"{albums_url}/{album_id}"
        album_posts = f"{album_url}/posts"

        for method, url, payload in (
            ("GET", albums_url, None),
            ("POST", albums_url, {"name": "Поездка"}),
            ("GET", album_posts, None),
            ("PATCH", album_url, {"name": "Переименован"}),
            ("DELETE", album_url, None),
        ):
            self.assertEqual((await request(app, method, url, payload=payload))[0], 401)

        for name in (" ", "a" * 81, "bad\x00"):
            status, _, _ = await request(
                app, "POST", albums_url, bearer="session", payload={"name": name}
            )
            self.assertEqual(status, 422)
        albums.create.assert_not_awaited()
        status, headers, data = await request(
            app, "POST", albums_url, bearer="session", payload={"name": " Поездка "}
        )
        self.assertEqual(
            (status, data), (201, {"id": str(album_id), "name": "Поездка"})
        )
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        albums.create.assert_awaited_once_with("Поездка")

        status, _, data = await request(app, "GET", albums_url, bearer="session")
        self.assertEqual(
            (status, data),
            (
                200,
                [
                    {
                        "id": str(album_id),
                        "name": "Поездка",
                        "cover": {"post_id": str(post_id), "photo_id": str(photo_id)},
                    }
                ],
            ),
        )
        auth.current_account.reset_mock()
        status, _, data = await request(app, "GET", album_posts, bearer="session")
        auth.current_account.assert_awaited_once_with("session")
        self.assertEqual(status, 200)
        self.assertEqual(
            data,
            {
                "items": [],
                "limit": 20,
                "offset": 0,
                "next_offset": None,
                "previous_offset": None,
            },
        )

        self.assertEqual(
            (
                await request(
                    app, "PATCH", album_url, bearer="session", payload={"name": " "}
                )
            )[0],
            422,
        )
        albums.update.assert_not_awaited()
        albums.update.return_value = SimpleNamespace(id=album_id, name="Тест")
        status, _, renamed = await request(
            app, "PATCH", album_url, bearer="session", payload={"name": " Тест "}
        )
        self.assertEqual(
            (status, renamed), (200, {"id": str(album_id), "name": "Тест"})
        )
        albums.update.assert_awaited_once_with(
            album_id, name="Тест", cover_photo_id=None, update_cover=False
        )
        status, headers, body = await request(
            app, "DELETE", album_url, bearer="session"
        )
        self.assertEqual((status, body), (204, None))
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        albums.delete.assert_awaited_once_with(album_id)
        albums.delete.side_effect = AlbumNotFoundError
        self.assertEqual(
            (await request(app, "DELETE", album_url, bearer="session"))[0], 404
        )

    async def test_manage_shared_album(self) -> None:
        album = SimpleNamespace(id=uuid4(), name="Before")
        repo = Mock(spec_set=AlbumsRepository)
        repo.lock.side_effect = lambda value: album if value == album.id else None
        service = AlbumsService(repo, transaction, Mock(spec_set=PostsRepository))
        self.assertEqual((await service.update(album.id, name="After")).name, "After")
        await service.delete(album.id)
        repo.remove.assert_awaited_once_with(album)
        repo.lock.side_effect = lambda value: None
        with self.assertRaises(AlbumNotFoundError):
            await service.update(album.id, name="Not here")
        with self.assertRaises(AlbumNotFoundError):
            await service.delete(album.id)

    async def test_manual_cover_requires_visible_album_photo_and_can_reset(
        self,
    ) -> None:
        album_id, photo_id = uuid4(), uuid4()
        album = SimpleNamespace(name="Before", cover_photo_id=None)
        repo = Mock(spec_set=AlbumsRepository)
        repo.lock.side_effect = lambda value: album if value == album_id else None
        service = AlbumsService(repo, transaction, Mock(spec_set=PostsRepository))

        repo.lock_cover_photo.side_effect = lambda target_album, target_photo: False
        with self.assertRaises(AlbumCoverUnavailableError):
            await service.update(
                album_id, name="After", cover_photo_id=photo_id, update_cover=True
            )
        repo.lock.assert_not_awaited()
        self.assertEqual((album.name, album.cover_photo_id), ("Before", None))

        repo.lock_cover_photo.side_effect = lambda target_album, target_photo: (
            (
                target_album,
                target_photo,
            )
            == (album_id, photo_id)
        )
        await service.update(
            album_id, name="After", cover_photo_id=photo_id, update_cover=True
        )
        self.assertEqual((album.name, album.cover_photo_id), ("After", photo_id))
        await service.update(album_id, name="Renamed")
        self.assertEqual(album.cover_photo_id, photo_id)
        await service.update(album_id, update_cover=True)
        self.assertEqual(album.name, "Renamed")
        self.assertIsNone(album.cover_photo_id)
        self.assertEqual(repo.lock_cover_photo.await_count, 2)

    async def test_move_locks_albums_in_uuid_order_before_clearing_source_cover(
        self,
    ) -> None:
        repo = Mock(spec_set=AlbumsRepository)
        service = AlbumsService(repo, transaction, Mock(spec_set=PostsRepository))
        post_id = uuid4()
        first, second = UUID(int=1), UUID(int=2)
        for source, destination in ((first, second), (second, first), (second, None)):
            with self.subTest(source=source, destination=destination):
                repo.reset_mock()
                repo.get_assignment.return_value = SimpleNamespace(album_id=source)
                repo.lock.side_effect = lambda album_id: SimpleNamespace(id=album_id)
                await service.assign_locked_post(post_id, destination)
                locked = [first, second] if destination is not None else [source]
                self.assertEqual(
                    repo.mock_calls,
                    [
                        call.get_assignment(post_id),
                        *(call.lock(album_id) for album_id in locked),
                        call.clear_cover_for_post(source, post_id),
                        call.assign(post_id, destination),
                    ],
                )

    async def test_same_or_missing_destination_does_not_clear_cover_or_move_post(
        self,
    ) -> None:
        repo = Mock(spec_set=AlbumsRepository)
        service = AlbumsService(repo, transaction, Mock(spec_set=PostsRepository))
        post_id, source, destination = uuid4(), UUID(int=1), UUID(int=2)
        repo.get_assignment.return_value = SimpleNamespace(album_id=source)
        repo.lock.side_effect = lambda album_id: (
            SimpleNamespace(id=source) if album_id == source else None
        )
        await service.assign_locked_post(post_id, source)
        with self.assertRaises(AlbumNotFoundError):
            await service.assign_locked_post(post_id, destination)
        repo.clear_cover_for_post.assert_not_awaited()
        repo.assign.assert_not_awaited()

    async def test_bulk_album_routes_are_removed(self) -> None:
        album = f"/api/v1/albums/{uuid4()}"
        self.assertEqual((await request(app, "GET", f"{album}/candidates"))[0], 404)
        status, headers, _ = await request(
            app, "POST", f"{album}/posts", payload={"post_ids": [str(uuid4())]}
        )
        self.assertEqual(status, 405)
        self.assertEqual(headers[b"allow"], b"GET")

    async def test_cover_update_requires_auth_and_validates_body(self) -> None:
        auth, albums = AsyncMock(), AsyncMock()
        author_id, album_id, photo_id = (uuid4() for _ in range(3))
        auth.current_account.return_value = SimpleNamespace(id=author_id, role="member")
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_albums_service] = lambda: albums
        self.addCleanup(app.dependency_overrides.clear)
        album = f"/api/v1/albums/{album_id}"
        body = {"cover_photo_id": str(photo_id)}
        self.assertEqual((await request(app, "PATCH", album, payload=body))[0], 401)
        self.assertEqual(
            (
                await request(
                    app, "PUT", f"{album}/cover", bearer="session", payload=body
                )
            )[0],
            404,
        )
        for invalid in (
            {},
            {"cover_photo_id": "no-id"},
            {"name": None},
            {"photo_id": str(photo_id)},
        ):
            self.assertEqual(
                (await request(app, "PATCH", album, bearer="session", payload=invalid))[
                    0
                ],
                422,
            )
        albums.update.assert_not_awaited()
        albums.update.return_value = SimpleNamespace(id=album_id, name="Album")
        status, headers, updated = await request(
            app, "PATCH", album, bearer="session", payload=body
        )
        self.assertEqual(
            (status, updated), (200, {"id": str(album_id), "name": "Album"})
        )
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        albums.update.assert_awaited_once_with(
            album_id, name=None, cover_photo_id=photo_id, update_cover=True
        )
        status, _, _ = await request(
            app, "PATCH", album, bearer="session", payload={"cover_photo_id": None}
        )
        self.assertEqual(status, 200)
        albums.update.assert_awaited_with(
            album_id, name=None, cover_photo_id=None, update_cover=True
        )
        albums.update.side_effect = AlbumCoverUnavailableError
        self.assertEqual(
            (await request(app, "PATCH", album, bearer="session", payload=body))[0], 404
        )
