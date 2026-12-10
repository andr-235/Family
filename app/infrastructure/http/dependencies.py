from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.utils.passwords import verify_password
from app.infrastructure.chat_events import ChatEvents
from app.infrastructure.http.file_responses import ZipResponse, open_zip
from app.infrastructure.media_storage import MediaStorage
from app.models.account import Account
from app.repositories.accounts import AccountsRepository
from app.repositories.albums import AlbumsRepository
from app.repositories.chat import ChatRepository
from app.repositories.comments import CommentsRepository
from app.repositories.exports import ExportsRepository
from app.repositories.invitations import InvitationsRepository
from app.repositories.likes import LikesRepository
from app.repositories.photos import PhotosRepository
from app.repositories.posts import PostsRepository
from app.repositories.sessions import SessionsRepository
from app.repositories.videos import VideosRepository
from app.schemas.photos import PhotoZipRequest
from app.services.accounts import AccountsService
from app.services.albums import AlbumsService
from app.services.auth import AuthService
from app.services.chat import ChatService
from app.services.chat_push import ChatPushService
from app.services.comments import CommentsService
from app.services.exports import ExportsService
from app.services.invitations import InvitationsService
from app.services.likes import LikesService
from app.services.photos import PhotosService
from app.services.posts import PostsService
from app.services.videos import VideosService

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
    events: ChatEvents = request.app.state.chat_events
    return AuthService(
        accounts=AccountsRepository(session),
        sessions=SessionsRepository(session),
        verify_password=verify_password,
        begin=session.begin,
        session_ttl=request.app.state.session_ttl,
        limiter=request.app.state.login_limiter,
        sessions_changed=events.revalidate_sessions,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_account(
    credentials: BearerCredentials, service: AuthServiceDep
) -> Account:
    account = await service.current_account(credentials.credentials)
    if account is None:
        raise HTTPException(
            401, "Нет действующей сессии", headers={"WWW-Authenticate": "Bearer"}
        )
    return account


CurrentAccountDep = Annotated[Account, Depends(get_current_account)]


async def require_owner(account: CurrentAccountDep) -> Account:
    if account.role != "owner":
        raise HTTPException(403, "Нужны права владельца.")
    return account


OwnerAccountDep = Annotated[Account, Depends(require_owner)]


async def get_invitations_service(
    request: Request, session: DbSessionDep
) -> InvitationsService:
    return InvitationsService(
        AccountsRepository(session),
        InvitationsRepository(session),
        session.begin,
        public_origin=request.app.state.invitation_public_origin,
    )


InvitationsServiceDep = Annotated[InvitationsService, Depends(get_invitations_service)]


async def get_exports_service(
    request: Request, session: DbSessionDep
) -> ExportsService:
    storage: MediaStorage = request.app.state.media_storage
    return ExportsService(ExportsRepository(session), storage, session.begin)


ExportsServiceDep = Annotated[ExportsService, Depends(get_exports_service)]


async def open_family_zip(
    _account: OwnerAccountDep, service: ExportsServiceDep
) -> AsyncIterator[ZipResponse]:
    async with open_zip(service.family_zip, "family-export.zip") as response:
        yield response


FamilyZipDep = Annotated[ZipResponse, Depends(open_family_zip, scope="request")]


async def get_photos_service(request: Request, session: DbSessionDep) -> PhotosService:
    storage: MediaStorage = request.app.state.media_storage
    return PhotosService(PhotosRepository(session), storage, session.begin)


PhotosServiceDep = Annotated[PhotosService, Depends(get_photos_service)]


async def open_photo_zip(
    payload: PhotoZipRequest, service: PhotosServiceDep
) -> AsyncIterator[ZipResponse]:
    if payload.post_id is not None:
        filename = f"family-{payload.post_id}.zip"
    elif payload.album_id is not None:
        filename = f"family-album-{payload.album_id}.zip"
    else:
        filename = "family-selected-photos.zip"
    async with open_zip(
        lambda output: service.zip(
            output,
            post_id=payload.post_id,
            album_id=payload.album_id,
            photo_ids=payload.photo_ids,
        ),
        filename,
    ) as response:
        yield response


PhotoZipDep = Annotated[ZipResponse, Depends(open_photo_zip, scope="request")]


async def get_videos_service(request: Request, session: DbSessionDep) -> VideosService:
    storage: MediaStorage = request.app.state.media_storage
    return VideosService(VideosRepository(session), storage, session.begin)


VideosServiceDep = Annotated[VideosService, Depends(get_videos_service)]


async def get_chat_service(
    request: Request,
    session: DbSessionDep,
    photos: PhotosServiceDep,
    videos: VideosServiceDep,
) -> ChatService:
    events: ChatEvents = request.app.state.chat_events
    return ChatService(
        ChatRepository(session), photos, videos, session.begin, changed=events.publish
    )


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]


async def get_chat_push_service(request: Request) -> ChatPushService | None:
    return request.app.state.chat_push


ChatPushDep = Annotated[ChatPushService | None, Depends(get_chat_push_service)]


async def get_albums_service(session: DbSessionDep) -> AlbumsService:
    return AlbumsService(
        AlbumsRepository(session), session.begin, PostsRepository(session)
    )


AlbumsServiceDep = Annotated[AlbumsService, Depends(get_albums_service)]


async def get_posts_service(
    session: DbSessionDep,
    photos: PhotosServiceDep,
    videos: VideosServiceDep,
    albums: AlbumsServiceDep,
) -> PostsService:
    return PostsService(
        PostsRepository(session),
        session.begin,
        photos,
        videos,
        albums,
        CommentsRepository(session),
    )


PostsServiceDep = Annotated[PostsService, Depends(get_posts_service)]


async def get_accounts_service(session: DbSessionDep) -> AccountsService:
    return AccountsService(AccountsRepository(session), session.begin)


AccountsServiceDep = Annotated[AccountsService, Depends(get_accounts_service)]


async def get_comments_service(session: DbSessionDep) -> CommentsService:
    return CommentsService(CommentsRepository(session), session.begin)


CommentsServiceDep = Annotated[CommentsService, Depends(get_comments_service)]


async def get_likes_service(session: DbSessionDep) -> LikesService:
    return LikesService(LikesRepository(session), session.begin)


LikesServiceDep = Annotated[LikesService, Depends(get_likes_service)]


async def read_avatar_body(request: Request) -> bytes:
    return await request.body()


AvatarBodyDep = Annotated[bytes, Depends(read_avatar_body)]
