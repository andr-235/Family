import argparse
import sys
import warnings
from collections.abc import Awaitable, Callable
from getpass import GetPassWarning, getpass
from uuid import UUID

from pydantic import SecretStr, ValidationError

from app.schemas.console import OwnerCreateInput


async def run_accounts_cli(
    create_owner: Callable[[str, str], Awaitable[UUID | None]],
) -> None:
    parser = argparse.ArgumentParser(description="Служебные команды Family")
    parser.add_argument("command", choices=["create-owner"])
    parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Нужен интерактивный терминал.")

    try:
        login = input("Логин владельца: ")
        with warnings.catch_warnings():
            warnings.simplefilter("error", GetPassWarning)
            password = getpass("Пароль: ")
            confirmation = getpass("Повтори пароль: ")
    except GetPassWarning:
        raise SystemExit("Терминал не поддерживает скрытый ввод пароля.") from None
    except EOFError, KeyboardInterrupt:
        raise SystemExit("Создание владельца отменено.") from None

    try:
        account = OwnerCreateInput(
            login=login,
            password=SecretStr(password),
            password_confirmation=SecretStr(confirmation),
        )
    except ValidationError as exc:
        errors = exc.errors(include_input=False, include_context=False)
        if any(error["loc"] == ("password_confirmation",) for error in errors):
            raise SystemExit("Пароли не совпадают.") from None
        raise SystemExit("Логин и пароль не должны быть пустыми.") from None

    owner_id = await create_owner(account.login, account.password.get_secret_value())
    if owner_id is None:
        raise SystemExit("Владелец уже существует или логин занят.")
    print(f"Владелец создан: {owner_id}")
