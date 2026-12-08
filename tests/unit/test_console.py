from contextlib import redirect_stdout
from io import StringIO
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.console.accounts import run_accounts_cli


class OwnerCliTest(IsolatedAsyncioTestCase):
    async def test_valid_confirmation_calls_service_without_echo(self) -> None:
        owner = uuid4()
        create_owner = AsyncMock(return_value=owner)
        secret = " test-only password "
        output = StringIO()
        with (
            patch("sys.argv", ["app.cli", "create-owner"]),
            patch("sys.stdin.isatty", return_value=True),
            patch("builtins.input", return_value="Owner"),
            patch("app.console.accounts.getpass", side_effect=[secret, secret]),
            redirect_stdout(output),
        ):
            await run_accounts_cli(create_owner)
        create_owner.assert_awaited_once_with("Owner", secret)
        self.assertIn(str(owner), output.getvalue())
        self.assertNotIn(secret, output.getvalue())

    async def test_bad_input_never_calls_service(self) -> None:
        create_owner = AsyncMock()
        cases = [
            ("owner", "first secret", "second secret"),
            (" ", "first secret", "first secret"),
            ("owner", " ", " "),
        ]
        for login, password, confirmation in cases:
            with (
                self.subTest(login=login, matching=password == confirmation),
                patch("sys.argv", ["app.cli", "create-owner"]),
                patch("sys.stdin.isatty", return_value=True),
                patch("builtins.input", return_value=login),
                patch(
                    "app.console.accounts.getpass", side_effect=[password, confirmation]
                ),
                self.assertRaises(SystemExit) as failure,
            ):
                await run_accounts_cli(create_owner)
            if password.strip():
                self.assertNotIn(password, str(failure.exception))
        create_owner.assert_not_awaited()
