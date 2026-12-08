from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.utils.passwords import verify_password
from app.models.account import Account
from app.repositories.accounts import AccountsRepository
from app.repositories.sessions import SessionsRepository
from app.services.auth import AuthService

BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]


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


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def invalid_session() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail="Нет действующей сессии",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_account(
    credentials: BearerCredentials, service: AuthServiceDep
) -> Account:
    account = await service.current_account(credentials.credentials)
    if account is None:
        raise invalid_session()
    return account


CurrentAccountDep = Annotated[Account, Depends(get_current_account)]
