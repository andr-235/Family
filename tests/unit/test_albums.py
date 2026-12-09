from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from app.api.dependencies import (
    get_albums_service,
    get_auth_service,
    get_posts_service,
)
from app.repositories.albums import AlbumsRepository
from app.services.albums import AlbumsService
from app.services.errors import (
    AlbumAssignmentConflictError,
    AlbumCoverUnavailableError,
    AlbumNotFoundError,
    PostForbiddenError,
    PostNotFoundError,
)
from main import app
from tests.http_helpers import request


@asynccontextmanager
async def transaction():
    yield


class AlbumsTest(IsolatedAsyncioTestCase):
    async def test_author_is_required_to_move_or_remove_a_post(self) -> None:
        post_id, owner, other, album_id = (uuid4() for _ in range(4))
        repo = Mock(spec_set=AlbumsRepository)
        repo.get_post_author.return_value = owner
        repo.lock.return_value = SimpleNamespace(id=album_id)
        service = AlbumsService(repo, transaction)

        with self.assertRaises(PostForbiddenError):
            await service.set_assignment(post_id, other, album_id)
        repo.assign.assert_not_awaited()

        await service.set_assignment(post_id, owner, album_id)
        repo.get_post_author.assert_awaited_with(post_id, lock=True)
        repo.assign.assert_awaited_once_with(post_id, album_id)

        await service.set_assignment(post_id, owner, None)
        repo.assign.assert_awaited_with(post_id, None)

        repo.lock.return_value = None
        with self.assertRaises(AlbumNotFoundError):
            await service.set_assignment(post_id, owner, album_id)
        repo.get_post_author.return_value = None
        with self.assertRaises(PostNotFoundError):
            await service.set_assignment(post_id, owner, None)
        self.assertEqual(repo.assign.await_count, 2)

    async def test_album_routes_validate_input_and_require_session(self) -> None:
        auth, albums, posts = AsyncMock(), AsyncMock(), AsyncMock()
        author_id, album_id, post_id = (uuid4() for _ in range(3))
        auth.current_account.return_value = SimpleNamespace(id=author_id, role="member")
        albums.create.return_value = SimpleNamespace(id=album_id, name="Поездка")
        photo_id = uuid4()
        albums.list.return_value = [(albums.create.return_value, post_id, photo_id)]
        albums.posts.return_value = []
        albums.get_assignment.return_value = album_id
        posts.unread_comments.return_value = {}
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_albums_service] = lambda: albums
        app.dependency_overrides[get_posts_service] = lambda: posts
        self.addCleanup(app.dependency_overrides.clear)
        albums_url = "/api/v1/albums"
        album_url = f"{albums_url}/{album_id}"
        album_posts = f"{album_url}/posts"
        assignment = f"/api/v1/posts/{post_id}/album"

        for method, url, payload in (
            ("GET", albums_url, None),
            ("POST", albums_url, {"name": "Поездка"}),
            ("GET", album_posts, None),
            ("PATCH", album_url, {"name": "Переименован"}),
            ("DELETE", album_url, None),
            ("GET", assignment, None),
            ("PUT", assignment, {"album_id": None}),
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
        status, _, data = await request(app, "GET", album_posts, bearer="session")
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

        status, _, data = await request(app, "GET", assignment, bearer="session")
        self.assertEqual((status, data), (200, {"album_id": str(album_id)}))
        status, headers, data = await request(
            app, "PUT", assignment, bearer="session", payload={"album_id": None}
        )
        self.assertEqual((status, data), (204, None))
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        albums.set_assignment.assert_awaited_once_with(post_id, author_id, None)

        self.assertEqual(
            (
                await request(
                    app, "PATCH", album_url, bearer="session", payload={"name": " "}
                )
            )[0],
            422,
        )
        albums.rename.assert_not_awaited()
        albums.rename.return_value = SimpleNamespace(id=album_id, name="Тест")
        status, _, renamed = await request(
            app, "PATCH", album_url, bearer="session", payload={"name": " Тест "}
        )
        self.assertEqual(
            (status, renamed), (200, {"id": str(album_id), "name": "Тест"})
        )
        albums.rename.assert_awaited_once_with(album_id, "Тест")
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
        repo.lock.return_value = album
        service = AlbumsService(repo, transaction)
        self.assertEqual((await service.rename(album.id, "After")).name, "After")
        await service.delete(album.id)
        repo.remove.assert_awaited_once_with(album)
        repo.lock.return_value = None
        with self.assertRaises(AlbumNotFoundError):
            await service.rename(album.id, "Not here")
        with self.assertRaises(AlbumNotFoundError):
            await service.delete(album.id)

    async def test_manual_cover_requires_visible_album_photo_and_can_reset(
        self,
    ) -> None:
        album_id, photo_id = uuid4(), uuid4()
        album = SimpleNamespace(cover_photo_id=None)
        repo = Mock(spec_set=AlbumsRepository)
        repo.lock.return_value = album
        service = AlbumsService(repo, transaction)

        repo.lock_cover_photo.return_value = False
        with self.assertRaises(AlbumCoverUnavailableError):
            await service.set_cover(album_id, photo_id)
        repo.lock.assert_not_awaited()
        self.assertIsNone(album.cover_photo_id)

        repo.lock_cover_photo.return_value = True
        await service.set_cover(album_id, photo_id)
        self.assertEqual(album.cover_photo_id, photo_id)
        await service.set_cover(album_id, None)
        self.assertIsNone(album.cover_photo_id)
        self.assertEqual(repo.lock_cover_photo.await_count, 2)

    async def test_bulk_add_checks_all_posts_and_does_not_move_silently(self) -> None:
        album_id, first, second, owner, other = (uuid4() for _ in range(5))
        repo = Mock(spec_set=AlbumsRepository)
        repo.lock.return_value = SimpleNamespace(id=album_id)
        service = AlbumsService(repo, transaction)

        repo.lock_post_authors.return_value = {first: owner}
        with self.assertRaises(PostNotFoundError):
            await service.add_posts(album_id, owner, [first, second])
        repo.lock_post_authors.return_value = {first: owner, second: other}
        with self.assertRaises(PostForbiddenError):
            await service.add_posts(album_id, owner, [first, second])
        repo.lock_post_authors.return_value = {first: owner, second: owner}
        repo.assigned_elsewhere.return_value = True
        with self.assertRaises(AlbumAssignmentConflictError):
            await service.add_posts(album_id, owner, [first, second])
        repo.assign.assert_not_awaited()

        repo.assigned_elsewhere.return_value = False
        await service.add_posts(album_id, owner, [first, second, first])
        repo.lock_post_authors.assert_awaited_with([first, second])
        self.assertEqual(repo.assign.await_count, 2)

    async def test_cover_and_bulk_routes_require_auth_and_validate_limits(self) -> None:
        auth, albums = AsyncMock(), AsyncMock()
        author_id, album_id, post_id, photo_id = (uuid4() for _ in range(4))
        auth.current_account.return_value = SimpleNamespace(id=author_id, role="member")
        app.dependency_overrides[get_auth_service] = lambda: auth
        app.dependency_overrides[get_albums_service] = lambda: albums
        self.addCleanup(app.dependency_overrides.clear)
        album = f"/api/v1/albums/{album_id}"
        cover = f"{album}/cover"
        posts = f"{album}/posts"
        body = {"photo_id": str(photo_id)}
        self.assertEqual((await request(app, "PUT", cover, payload=body))[0], 401)
        self.assertEqual(
            (await request(app, "POST", posts, payload={"post_ids": [str(post_id)]}))[
                0
            ],
            401,
        )
        self.assertEqual((await request(app, "GET", f"{album}/candidates"))[0], 401)
        for invalid in ([], [str(post_id)] * 51):
            self.assertEqual(
                (
                    await request(
                        app,
                        "POST",
                        posts,
                        bearer="session",
                        payload={"post_ids": invalid},
                    )
                )[0],
                422,
            )
        status, headers, _ = await request(
            app, "PUT", cover, bearer="session", payload=body
        )
        self.assertEqual(status, 204)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        albums.set_cover.assert_awaited_once_with(album_id, photo_id)
        albums.set_cover.side_effect = AlbumCoverUnavailableError
        self.assertEqual(
            (await request(app, "PUT", cover, bearer="session", payload=body))[0], 404
        )
        status, _, _ = await request(
            app, "POST", posts, bearer="session", payload={"post_ids": [str(post_id)]}
        )
        self.assertEqual(status, 204)
        albums.add_posts.assert_awaited_once_with(album_id, author_id, [post_id])
