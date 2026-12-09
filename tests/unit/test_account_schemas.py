from datetime import UTC, datetime
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock
from uuid import uuid4

from pydantic import ValidationError

from app.infrastructure.http.dependencies import (
    get_accounts_service,
    get_auth_service,
    get_invitations_service,
)
from app.schemas.auth import ChangePasswordRequest, LoginRequest
from app.schemas.console import OwnerCreateInput
from app.schemas.invitations import InvitationAccept
from main import app
from tests.http_helpers import request


class CredentialSchemaTest(TestCase):
    def test_password_spaces_and_login_casing_are_preserved(self) -> None:
        password = " Secret with padding "
        user = {"login": " USER ", "password": password}
        login = LoginRequest(**user)
        invitation = InvitationAccept(**user, token="token")
        owner = OwnerCreateInput(**user, password_confirmation=password)
        change = ChangePasswordRequest(current_password=password, new_password=password)
        for credentials in (login, invitation, owner):
            self.assertEqual(credentials.login, user["login"])
            self.assertEqual(credentials.password.get_secret_value(), password)
        self.assertEqual(change.new_password.get_secret_value(), password)
        self.assertNotIn(password, repr(login))

    def test_login_validation_text_has_no_raw_password_input(self) -> None:
        try:
            LoginRequest.model_validate(
                {"login": "valid", "password": {"raw": "never-show-me"}}
            )
        except ValidationError as error:
            self.assertNotIn("never-show-me", str(error))
        else:
            self.fail("Password mappings must be rejected")

    def test_cli_rejects_nul_in_login(self) -> None:
        with self.assertRaises(ValidationError):
            OwnerCreateInput(
                login="owner\x00name",
                password="pass",
                password_confirmation="pass",
            )


class AccountSchemaApiTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.auth = AsyncMock()
        self.invitations = AsyncMock()
        self.accounts = AsyncMock()
        app.dependency_overrides.update(
            {
                get_auth_service: lambda: self.auth,
                get_invitations_service: lambda: self.invitations,
                get_accounts_service: lambda: self.accounts,
            }
        )
        self.addCleanup(app.dependency_overrides.clear)

    async def test_invalid_login_never_reaches_auth_or_invitation_service(self) -> None:
        for path, extra in (
            ("/api/v1/auth/login", {}),
            ("/api/v1/invitations/accept", {"token": "token"}),
        ):
            status, _, body = await request(
                app,
                "POST",
                path,
                payload={
                    "login": "bad\x00login",
                    "password": "unreflected-password",
                    **extra,
                },
            )
            self.assertEqual(status, 422)
            assert isinstance(body, dict)
            self.assertEqual(body["detail"][0]["loc"], ["body", "login"])
            self.assertNotIn("unreflected-password", str(body))
        self.auth.login.assert_not_awaited()
        self.invitations.accept.assert_not_awaited()

    async def test_account_and_storage_responses_validate_object_attributes(
        self,
    ) -> None:
        account = SimpleNamespace(
            id=uuid4(), login="member", role="member", created_at=datetime.now(UTC)
        )
        usage = {
            "photos_bytes": 1,
            "videos_bytes": 2,
            "total_bytes": 3,
            "pending_cleanup_bytes": 0,
        }
        self.auth.current_account.return_value = account
        self.invitations.accept.return_value = account
        self.accounts.storage_usage.return_value = SimpleNamespace(**usage)
        status, _, me = await request(app, "GET", "/api/v1/me", bearer="session")
        self.assertEqual(status, 200)
        assert isinstance(me, dict)
        self.assertEqual(set(me), {"id", "login", "role", "created_at"})
        self.assertEqual(me["id"], str(account.id))
        status, _, invited = await request(
            app,
            "POST",
            "/api/v1/invitations/accept",
            payload={"login": "member", "password": "pass", "token": "token"},
        )
        self.assertEqual((status, invited), (201, me))
        status, _, storage = await request(
            app, "GET", "/api/v1/me/storage/usage", bearer="session"
        )
        self.assertEqual((status, storage), (200, usage))
