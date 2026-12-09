from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock

from fastapi import FastAPI

from app.api.accounts import router
from app.core.middleware import apply_api_cache_policy
from app.infrastructure.http.dependencies import get_accounts_service, get_auth_service
from app.repositories.accounts import AccountsRepository
from app.services.accounts import AccountsService
from tests.http_helpers import request


class StorageUsageTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.app = FastAPI()
        self.app.include_router(router, prefix="/api/v1")
        self.app.middleware("http")(apply_api_cache_policy)
        self.repository = Mock(spec_set=AccountsRepository)
        self.repository.original_bytes.return_value = (120, 45, 80)
        auth = AsyncMock()
        auth.current_account.side_effect = {
            "owner": SimpleNamespace(role="owner"),
            "member": SimpleNamespace(role="member"),
        }.get
        self.app.dependency_overrides[get_auth_service] = lambda: auth
        self.app.dependency_overrides[get_accounts_service] = lambda: AccountsService(
            self.repository, Mock()
        )

    async def test_report_requires_a_valid_session(self) -> None:
        for token in (None, "expired"):
            with self.subTest(token=token):
                status, _, _ = await request(
                    self.app, "GET", "/api/v1/me/storage/usage", bearer=token
                )
                self.assertEqual(status, 401)
        self.repository.original_bytes.assert_not_awaited()

    async def test_both_members_get_the_same_private_totals(self) -> None:
        for token in ("owner", "member"):
            with self.subTest(token=token):
                status, headers, data = await request(
                    self.app, "GET", "/api/v1/me/storage/usage", bearer=token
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
