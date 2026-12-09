from contextlib import asynccontextmanager
from io import BytesIO
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from PIL import Image

from app.api.dependencies import get_auth_service, get_profiles_service
from app.api.profiles import MAX_AVATAR_BYTES
from app.infrastructure.photo_preview import render_avatar
from app.infrastructure.photo_storage import InvalidPhotoError
from app.repositories.profiles import ProfilesRepository
from app.services.profiles import ProfilesService
from main import app
from tests.http_helpers import png, request


@asynccontextmanager
async def transaction():
    yield


class ProfilesTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.account_id = uuid4()
        self.revision = uuid4()
        self.auth = AsyncMock()
        self.auth.current_account.return_value = SimpleNamespace(
            id=self.account_id, role="member"
        )
        self.profiles = AsyncMock()
        self.profiles.list.return_value = [(self.account_id, "Моё имя", self.revision)]
        app.dependency_overrides[get_auth_service] = lambda: self.auth
        app.dependency_overrides[get_profiles_service] = lambda: self.profiles
        self.addCleanup(app.dependency_overrides.clear)

    async def test_names_are_private_and_can_only_update_current_profile(self) -> None:
        path = "/api/v1/me/profile"
        self.assertEqual((await request(app, "GET", "/api/v1/profiles"))[0], 401)
        self.assertEqual(
            (await request(app, "PATCH", path, payload={"display_name": None}))[0], 401
        )
        status, headers, profiles = await request(
            app, "GET", "/api/v1/profiles", bearer="session"
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(
            profiles,
            [
                {
                    "id": str(self.account_id),
                    "display_name": "Моё имя",
                    "avatar_revision": str(self.revision),
                }
            ],
        )
        for payload in (
            {"display_name": "   "},
            {"display_name": "bad\nname"},
            {"display_name": "a" * 61},
            {"display_name": "name", "account_id": str(uuid4())},
        ):
            self.assertEqual(
                (await request(app, "PATCH", path, bearer="session", payload=payload))[
                    0
                ],
                422,
            )
        self.profiles.rename.assert_not_awaited()
        self.assertEqual(
            (
                await request(
                    app,
                    "PATCH",
                    path,
                    bearer="session",
                    payload={"display_name": " Новое имя "},
                )
            )[0],
            204,
        )
        self.profiles.rename.assert_awaited_once_with(self.account_id, "Новое имя")
        self.assertEqual(
            (
                await request(
                    app, "PATCH", path, bearer="session", payload={"display_name": None}
                )
            )[0],
            204,
        )
        self.profiles.rename.assert_awaited_with(self.account_id, None)

    async def test_avatar_endpoints_require_session_and_use_safe_private_bytes(
        self,
    ) -> None:
        upload = "/api/v1/me/avatar"
        avatar = f"/api/v1/profiles/{self.account_id}/avatar/{self.revision}"
        self.assertEqual((await request(app, "PUT", upload, raw_body=png()))[0], 401)
        self.assertEqual((await request(app, "DELETE", upload))[0], 401)
        self.assertEqual((await request(app, "GET", avatar))[0], 401)
        self.assertEqual(
            (
                await request(
                    app,
                    "PUT",
                    upload,
                    bearer="session",
                    raw_body=b"x" * (MAX_AVATAR_BYTES + 1),
                )
            )[0],
            413,
        )
        self.profiles.upload_avatar.assert_not_awaited()
        data = png("blue")
        status, headers, _ = await request(
            app, "PUT", upload, bearer="session", raw_body=data
        )
        self.assertEqual(status, 204)
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.profiles.upload_avatar.assert_awaited_once_with(self.account_id, data)
        expected = render_avatar(data)
        self.profiles.avatar.return_value = expected
        status, headers, body = await request(app, "GET", avatar, bearer="session")
        self.assertEqual((status, body), (200, expected))
        self.assertEqual(headers[b"cache-control"], b"private, no-store")
        self.assertEqual(headers[b"x-content-type-options"], b"nosniff")
        self.assertEqual(headers[b"content-type"], b"image/jpeg")
        self.profiles.avatar.assert_awaited_once_with(self.account_id, self.revision)
        self.profiles.avatar.return_value = None
        self.assertEqual((await request(app, "GET", avatar, bearer="session"))[0], 404)
        self.assertEqual(
            (await request(app, "DELETE", upload, bearer="session"))[0], 204
        )
        self.profiles.clear_avatar.assert_awaited_once_with(self.account_id)

    async def test_upload_reencodes_and_rejects_non_images(self) -> None:
        repo = Mock(spec_set=ProfilesRepository)
        service = ProfilesService(repo, transaction)
        with self.assertRaises(InvalidPhotoError):
            await service.upload_avatar(self.account_id, b"not an image")
        repo.set_avatar.assert_not_awaited()
        with Image.new("RGB", (900, 600), color="blue") as photo, BytesIO() as raw:
            photo.save(raw, format="PNG")
            await service.upload_avatar(self.account_id, raw.getvalue())
        args, _ = repo.set_avatar.await_args
        self.assertEqual(args[0], self.account_id)
        with Image.open(BytesIO(args[1])) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(max(image.size), 256)
        self.assertLessEqual(len(args[1]), 262144)
