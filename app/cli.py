import asyncio
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

from app.console.accounts import run_accounts_cli
from app.core.db import create_session_factory, open_db_engine
from app.repositories.accounts import AccountsRepository
from app.services.accounts import AccountsService


async def create_owner(login: str, password: str) -> UUID | None:
    async with open_db_engine() as engine:
        factory = create_session_factory(engine)
        async with factory() as session:
            service = AccountsService(AccountsRepository(session), session.begin)
            return await service.create_owner(login, password)


def main() -> None:
    try:
        asyncio.run(
            run_accounts_cli(create_owner), loop_factory=asyncio.SelectorEventLoop
        )
    except ValidationError:
        raise SystemExit("Проверь настройки PostgreSQL в .env.") from None
    except SQLAlchemyError:
        raise SystemExit("Ошибка БД. Проверь подключение и миграции.") from None


if __name__ == "__main__":
    main()
