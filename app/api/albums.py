from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.infrastructure.http.dependencies import (
    AlbumsServiceDep,
    CurrentAccountDep,
    get_current_account,
)
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.schemas.albums import (
    AlbumListItem,
    AlbumName,
    AlbumResponse,
    AlbumUpdate,
)
from app.schemas.pagination import OffsetQuery
from app.schemas.posts import FeedResponse

router = APIRouter(
    prefix="/albums", tags=["albums"], dependencies=[Depends(get_current_account)]
)


@router.get(
    "",
    responses={
        200: {"description": "Список альбомов"},
        401: SESSION_REQUIRED,
    },
)
async def list_albums(service: AlbumsServiceDep) -> list[AlbumListItem]:
    albums = await service.list()
    return [AlbumListItem.model_validate(album) for album in albums]


@router.post(
    "",
    status_code=201,
    max_body_size=4 * 1024,
    responses={
        201: {"description": "Альбом создан"},
        401: SESSION_REQUIRED,
        413: {"description": "Слишком большое тело запроса"},
    },
)
async def create_album(
    payload: AlbumName,
    service: AlbumsServiceDep,
) -> AlbumResponse:
    album = await service.create(payload.name)
    return AlbumResponse.model_validate(album)


@router.patch(
    "/{album_id}",
    max_body_size=4 * 1024,
    responses={
        200: {"description": "Альбом обновлён"},
        401: SESSION_REQUIRED,
        404: {"description": "Альбом или фото для обложки недоступны"},
        413: {"description": "Слишком большое тело запроса"},
    },
)
async def update_album(
    album_id: UUID,
    payload: AlbumUpdate,
    service: AlbumsServiceDep,
) -> AlbumResponse:
    album = await service.update(album_id, **payload.changes())
    return AlbumResponse.model_validate(album)


@router.delete(
    "/{album_id}",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Альбом удалён"},
        401: SESSION_REQUIRED,
        404: {"description": "Альбом не найден"},
    },
)
async def delete_album(album_id: UUID, service: AlbumsServiceDep) -> None:
    await service.delete(album_id)


@router.get(
    "/{album_id}/posts",
    responses={
        200: {"description": "Страница публикаций альбома"},
        401: SESSION_REQUIRED,
        404: {"description": "Альбом не найден"},
    },
)
async def list_album_posts(
    album_id: UUID,
    account: CurrentAccountDep,
    service: AlbumsServiceDep,
    query: Annotated[OffsetQuery, Query()],
) -> FeedResponse:
    page = await service.posts_page(
        album_id, account.id, limit=query.limit, offset=query.offset
    )
    return FeedResponse.model_validate(page)
