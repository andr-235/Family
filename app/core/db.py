import asyncio

from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import PostgresSettings


def create_db_engine() -> AsyncEngine:
    settings = PostgresSettings()
    url = URL.create(
        "postgresql+psycopg",
        username=settings.user,
        password=settings.password.get_secret_value(),
        host="127.0.0.1",
        port=settings.port,
        database=settings.db,
    )
    return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def check_database() -> None:
    engine = create_db_engine()
    try:
        session_factory = create_session_factory(engine)
        async with session_factory() as session:
            print(await session.scalar(text("SELECT 1")))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    # Psycopg needs a selector loop on Windows.
    asyncio.run(check_database(), loop_factory=asyncio.SelectorEventLoop)
