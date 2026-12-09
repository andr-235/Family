from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.utils.passwords import verify_password
from app.infrastructure.login_limiter import LoginLimiter
from app.infrastructure.photo_storage import PhotoStorage
from app.models.account import Account
from app.repositories.accounts import AccountsRepository
from app.repositories.albums import AlbumsRepository
from app.repositories.comments import CommentsRepository
from app.repositories.favorites import FavoritesRepository
from app.repositories.invitations import InvitationsRepository
from app.repositories.posts import PostsRepository
from app.repositories.profiles import ProfilesRepository
from app.repositories.sessions import SessionsRepository
from app.services.albums import AlbumsService
from app.services.auth import AuthService
from app.services.comments import CommentsService
from app.services.favorites import FavoritesService
from app.services.invitations import InvitationsService
from app.services.posts import PostsService
from app.services.profiles import ProfilesService

BearerCredentials = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]


async def get_db_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


DbSessionDep = Annotated[AsyncSession, Depends(get_db_session)]


async def get_auth_service(
    request: Request,
    session: DbSessionDep,
) -> AuthService:
    return AuthService(
        accounts=AccountsRepository(session),
        sessions=SessionsRepository(session),
        verify_password=verify_password,
        begin=session.begin,
        session_ttl=request.app.state.session_ttl,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_login_limiter(request: Request) -> LoginLimiter | None:
    return request.app.state.login_limiter


LoginLimiterDep = Annotated[LoginLimiter | None, Depends(get_login_limiter)]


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


async def require_owner(account: CurrentAccountDep) -> Account:
    if account.role != "owner":
        raise HTTPException(403, "Нужны права владельца.")
    return account


OwnerAccountDep = Annotated[Account, Depends(require_owner)]


async def get_invitations_service(session: DbSessionDep) -> InvitationsService:
    return InvitationsService(
        AccountsRepository(session), InvitationsRepository(session), session.begin
    )


InvitationsServiceDep = Annotated[InvitationsService, Depends(get_invitations_service)]


async def get_posts_service(request: Request, session: DbSessionDep) -> PostsService:
    storage: PhotoStorage = request.app.state.photo_storage
    return PostsService(PostsRepository(session), storage, session.begin)


PostsServiceDep = Annotated[PostsService, Depends(get_posts_service)]


async def get_albums_service(session: DbSessionDep) -> AlbumsService:
    return AlbumsService(AlbumsRepository(session), session.begin)


AlbumsServiceDep = Annotated[AlbumsService, Depends(get_albums_service)]


async def get_favorites_service(session: DbSessionDep) -> FavoritesService:
    return FavoritesService(FavoritesRepository(session), session.begin)


FavoritesServiceDep = Annotated[FavoritesService, Depends(get_favorites_service)]


async def get_profiles_service(session: DbSessionDep) -> ProfilesService:
    return ProfilesService(ProfilesRepository(session), session.begin)


ProfilesServiceDep = Annotated[ProfilesService, Depends(get_profiles_service)]


async def get_comments_service(session: DbSessionDep) -> CommentsService:
    return CommentsService(CommentsRepository(session), session.begin)


CommentsServiceDep = Annotated[CommentsService, Depends(get_comments_service)]
