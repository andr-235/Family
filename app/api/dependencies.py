from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.utils.passwords import verify_password
from app.repositories.accounts import AccountsRepository
from app.repositories.sessions import SessionsRepository
from app.services.auth import AuthService


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


async def get_auth_service(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> AuthService:
    return AuthService(
        accounts=AccountsRepository(session),
        sessions=SessionsRepository(session),
        verify_password=verify_password,
        begin=session.begin,
        session_ttl=request.app.state.session_ttl,
    )
