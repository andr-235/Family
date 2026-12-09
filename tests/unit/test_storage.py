from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from fastapi import FastAPI

from app.api.dependencies import get_auth_service
from app.api.storage import get_storage_service, router
from app.repositories.storage import StorageRepository
from app.services.storage import StorageService
from tests.http_helpers import request


class StorageUsageTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.app = FastAPI()
        self.app.include_router(router)
        self.repository = Mock(spec_set=StorageRepository)
        self.repository.original_bytes.return_value = (120, 45, 80)
        auth = AsyncMock()
        auth.current_account.side_effect = {
            "owner": SimpleNamespace(role="owner"),
            "member": SimpleNamespace(role="member"),
        }.get
        self.app.dependency_overrides[get_auth_service] = lambda: auth
        self.app.dependency_overrides[get_storage_service] = lambda: StorageService(
            self.repository
        )

    async def test_report_requires_a_valid_session(self) -> None:
        for token in (None, "expired"):
            with self.subTest(token=token):
                status, _, _ = await request(
                    self.app, "GET", "/api/v1/storage/usage", bearer=token
                )
                self.assertEqual(status, 401)
        self.repository.original_bytes.assert_not_awaited()

    async def test_both_members_get_the_same_private_totals(self) -> None:
        for token in ("owner", "member"):
            with self.subTest(token=token):
                status, headers, data = await request(
                    self.app, "GET", "/api/v1/storage/usage", bearer=token
                )
                self.assertEqual(status, 200)
                self.assertEqual(headers[b"cache-control"], b"private, no-store")
                self.assertEqual(
                    data,
                    {
                        "photos_bytes": 120,
                        "videos_bytes": 45,
                        "total_bytes": 165,
                        "pending_cleanup_bytes": 80,
                    },
                )
