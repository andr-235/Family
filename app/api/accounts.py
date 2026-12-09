from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.infrastructure.http.dependencies import (
    AccountsServiceDep,
    AvatarBodyDep,
    CurrentAccountDep,
    get_current_account,
)
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.infrastructure.http.headers import PRIVATE_MEDIA, PRIVATE_NO_STORE
from app.schemas.accounts import (
    AccountResponse,
    FavoriteUpdate,
    MarkPostsSeen,
    ProfileName,
    ProfileResponse,
    StorageUsageResponse,
)
from app.schemas.pagination import OffsetQuery
from app.schemas.posts import FeedResponse

router = APIRouter()

MAX_AVATAR_BYTES = 2 * 1024 * 1024


@router.get(
    "/me",
    name="read_me",
    tags=["accounts"],
    responses={
        200: {"description": "Текущий аккаунт"},
        401: {"description": "Нет действующей сессии"},
    },
)
async def get_my_account(account: CurrentAccountDep) -> AccountResponse:
    return AccountResponse.model_validate(account)


@router.put(
    "/me/posts-seen",
    tags=["accounts"],
    status_code=204,
    response_class=Response,
    max_body_size=1024,
    responses={
        204: {"description": "Новые публикации отмечены просмотренными"},
        401: SESSION_REQUIRED,
        404: {"description": "Публикация не найдена"},
        413: {"description": "Слишком большое тело запроса"},
    },
)
async def mark_posts_seen(
    payload: MarkPostsSeen, account: CurrentAccountDep, service: AccountsServiceDep
) -> None:
    await service.mark_posts_seen(account.id, payload.through_post_id)


@router.get(
    "/me/storage/usage",
    dependencies=[Depends(get_current_account)],
    tags=["storage"],
    responses={
        200: {"description": "Использование хранилища"},
        401: SESSION_REQUIRED,
    },
)
async def get_storage_usage(service: AccountsServiceDep) -> StorageUsageResponse:
    usage = await service.storage_usage()
    return StorageUsageResponse.model_validate(usage)


@router.get(
    "/me/favorites",
    tags=["favorites"],
    responses={
        200: {"description": "Страница избранных публикаций"},
        401: SESSION_REQUIRED,
    },
)
async def list_favorites(
    account: CurrentAccountDep,
    service: AccountsServiceDep,
    query: Annotated[OffsetQuery, Query()],
) -> FeedResponse:
    page = await service.favorites_page(
        account.id, limit=query.limit, offset=query.offset
    )
    return FeedResponse.model_validate(page)


@router.put(
    "/me/favorites/{post_id}",
    status_code=204,
    response_class=Response,
    tags=["favorites"],
    max_body_size=1024,
    responses={
        413: {"description": "Слишком большое тело запроса"},
        204: {"description": "Состояние избранного сохранено"},
        401: SESSION_REQUIRED,
        404: {"description": "Публикация недоступна для добавления в избранное"},
    },
)
async def set_favorite(
    post_id: UUID,
    payload: FavoriteUpdate,
    account: CurrentAccountDep,
    service: AccountsServiceDep,
) -> None:
    await service.set_favorite(account.id, post_id, saved=payload.saved)


@router.get(
    "/profiles",
    tags=["profiles"],
    dependencies=[Depends(get_current_account)],
    responses={
        200: {"description": "Профили участников"},
        401: SESSION_REQUIRED,
    },
)
async def list_profiles(
    service: AccountsServiceDep,
) -> list[ProfileResponse]:
    profiles = await service.list_profiles()
    return [ProfileResponse.model_validate(profile) for profile in profiles]


@router.patch(
    "/me/profile",
    name="set_display_name",
    tags=["profiles"],
    status_code=204,
    response_class=Response,
    max_body_size=4 * 1024,
    responses={
        204: {"description": "Отображаемое имя обновлено"},
        401: SESSION_REQUIRED,
        413: {"description": "Слишком большое тело запроса"},
    },
)
async def update_my_profile(
    payload: ProfileName, account: CurrentAccountDep, service: AccountsServiceDep
) -> None:
    await service.rename_profile(account.id, payload.display_name)


@router.put(
    "/me/avatar",
    tags=["profiles"],
    status_code=204,
    response_class=Response,
    max_body_size=MAX_AVATAR_BYTES,
    openapi_extra={
        "requestBody": {
            "required": True,
            "description": "Байты JPEG, PNG или WebP; до 2 МиБ.",
            "content": {
                "application/octet-stream": {
                    "schema": {"type": "string", "format": "binary"}
                }
            },
        }
    },
    responses={
        204: {"description": "Аватар сохранён"},
        401: SESSION_REQUIRED,
        413: {"description": "Аватар больше 2 МиБ"},
        415: {"description": "Неподдерживаемое или повреждённое изображение"},
    },
)
async def upload_avatar(
    account: CurrentAccountDep, data: AvatarBodyDep, service: AccountsServiceDep
) -> None:
    await service.upload_avatar(account.id, data)


@router.delete(
    "/me/avatar",
    tags=["profiles"],
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Аватар удалён"},
        401: SESSION_REQUIRED,
    },
)
async def delete_avatar(
    account: CurrentAccountDep, service: AccountsServiceDep
) -> None:
    await service.clear_avatar(account.id)


@router.get(
    "/profiles/{account_id}/avatar/{revision}",
    tags=["profiles"],
    dependencies=[Depends(get_current_account)],
    response_class=Response,
    responses={
        200: {
            "description": "Аватар в формате JPEG",
            "content": {
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}}
            },
        },
        401: SESSION_REQUIRED,
        404: {"description": "Аватар не найден или версия устарела"},
    },
)
async def get_avatar(
    account_id: UUID,
    revision: UUID,
    service: AccountsServiceDep,
) -> Response:
    content = await service.get_avatar(account_id, revision)
    if content is None:
        raise HTTPException(404, "Аватар не найден.", headers=PRIVATE_NO_STORE)
    return Response(
        content,
        media_type="image/jpeg",
        headers=PRIVATE_MEDIA,
    )
