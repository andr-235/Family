from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.core.utils.pagination import MAX_OFFSET, next_offset_for
from app.infrastructure.http.dependencies import (
    get_accounts_service,
    get_current_account,
)
from app.services.post_views import PostsPage
from main import app


class ReviewHttpContractTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.account = SimpleNamespace(id=uuid4(), role="member")
        app.dependency_overrides[get_current_account] = lambda: self.account
        self.addCleanup(app.dependency_overrides.clear)

    def test_avatar_describes_a_required_binary_body(self) -> None:
        operation = app.openapi()["paths"]["/api/v1/me/avatar"]["put"]
        body = operation["requestBody"]
        self.assertTrue(body["required"])
        self.assertEqual(
            body["content"]["application/octet-stream"]["schema"],
            {"type": "string", "format": "binary"},
        )

    async def test_unexpected_api_error_is_a_private_generic_json(self) -> None:
        async def broken_service():
            raise RuntimeError("internal detail, not for the client")

        app.dependency_overrides[get_accounts_service] = broken_service
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://localhost",
        ) as client:
            response = await client.get("/api/v1/me/favorites")
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "Внутренняя ошибка сервера."})
        self.assertEqual(response.headers["cache-control"], "private, no-store")

    async def test_offset_validation_stops_before_querying_and_accepts_boundary(self):
        service = AsyncMock()
        service.favorites_page.return_value = PostsPage(
            items=[], limit=20, offset=MAX_OFFSET, next_offset=None
        )
        app.dependency_overrides[get_accounts_service] = lambda: service
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost"
        ) as client:
            response = await client.get(
                "/api/v1/me/favorites", params={"offset": MAX_OFFSET + 1}
            )
            self.assertEqual(response.status_code, 422)
            service.favorites_page.assert_not_awaited()

            response = await client.get(
                "/api/v1/me/favorites", params={"offset": MAX_OFFSET}
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["offset"], MAX_OFFSET)
            self.assertIsNone(response.json()["next_offset"])
            service.favorites_page.assert_awaited_once_with(
                self.account.id, limit=20, offset=MAX_OFFSET
            )

    def test_pagination_never_advertises_an_offset_outside_the_contract(self) -> None:
        self.assertEqual(next_offset_for(MAX_OFFSET - 20, 20, 21), MAX_OFFSET)
        self.assertIsNone(next_offset_for(MAX_OFFSET, 20, 21))
        self.assertIsNone(next_offset_for(MAX_OFFSET - 19, 20, 21))
