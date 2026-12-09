import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from app.core.db import open_db_engine
from app.models import Base

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)

target_metadata = Base.metadata


def run_migrations(connection: Connection | None = None) -> None:
    if connection is None:
        context.configure(dialect_name="postgresql", literal_binds=True)
    else:
        context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    async with open_db_engine() as engine:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)


def run_online_migrations() -> None:
    connection = context.config.attributes.get("connection")
    if connection is None:
        # Psycopg needs a selector loop on Windows.
        asyncio.run(run_async_migrations(), loop_factory=asyncio.SelectorEventLoop)
    else:
        run_migrations(connection)


if context.is_offline_mode():
    run_migrations()
else:
    run_online_migrations()
