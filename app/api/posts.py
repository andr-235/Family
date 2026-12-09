from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.infrastructure.http.dependencies import (
    CurrentAccountDep,
    PostsServiceDep,
    get_current_account,
)
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.infrastructure.http.post_requests import PostPayloadRoute
from app.schemas.posts import (
    CursorFeedResponse,
    FeedQuery,
    FeedWithAlbumsResponse,
    PostCreate,
    PostDetailResponse,
    PostEdit,
    PostPinUpdate,
    PostResponse,
    SearchPage,
    SearchQuery,
)

router = APIRouter(prefix="/posts", tags=["posts"], route_class=PostPayloadRoute)
POST_BODY_LIMIT = 64 * 1024


@router.get(
    "",
    response_model_exclude_unset=True,
    responses={
        200: {"description": "Страница ленты или публикаций за этот день"},
        401: SESSION_REQUIRED,
    },
)
async def list_posts(
    account: CurrentAccountDep,
    service: PostsServiceDep,
    query: Annotated[FeedQuery, Query()],
) -> FeedWithAlbumsResponse | CursorFeedResponse:
    page = await service.get_page(
        account.id,
        limit=query.limit,
        offset=query.offset,
        pin_first=query.pin_first,
        pagination=query.pagination,
        cursor=query.cursor,
        day=query.day,
        seen_through=(account.posts_seen_at or account.created_at)
        if query.day is None
        else None,
    )
    schema = CursorFeedResponse if page.offset is None else FeedWithAlbumsResponse
    return schema.model_validate(page)


@router.post(
    "",
    name="publish_post",
    status_code=201,
    max_body_size=POST_BODY_LIMIT,
    responses={
        201: {"description": "Публикация создана"},
        401: SESSION_REQUIRED,
        404: {"description": "Фото или видео для прикрепления недоступно"},
        413: {"description": "Слишком большой JSON публикации"},
        415: {"description": "Ожидается application/json"},
        422: {"description": "Некорректный JSON или состав публикации"},
    },
)
async def create_post(
    account: CurrentAccountDep,
    service: PostsServiceDep,
    payload: PostCreate,
) -> PostResponse:
    photo_ids, video_id = payload.attachment_ids()
    post = await service.create(
        account.id,
        payload.text,
        photo_ids,
        event_date=payload.event_date,
        video_id=video_id,
    )
    return PostResponse.model_validate(post)


@router.get(
    "/search",
    dependencies=[Depends(get_current_account)],
    responses={
        200: {"description": "Страница результатов поиска"},
        401: SESSION_REQUIRED,
    },
)
async def search_posts(
    query: Annotated[SearchQuery, Query()],
    service: PostsServiceDep,
) -> SearchPage:
    page = await service.search(
        q=query.q,
        date_from=query.date_from,
        date_to=query.date_to,
        album_id=query.album_id,
        limit=query.limit,
        offset=query.offset,
    )
    return SearchPage.model_validate(page)


@router.get(
    "/{post_id}",
    responses={
        200: {"description": "Доступная публикация"},
        401: SESSION_REQUIRED,
        404: {"description": "Публикация не найдена"},
    },
)
async def get_post(
    post_id: UUID,
    account: CurrentAccountDep,
    service: PostsServiceDep,
) -> PostDetailResponse:
    post = await service.get(post_id, account.id)
    return PostDetailResponse.model_validate(post)


@router.patch(
    "/{post_id}",
    name="edit_post",
    max_body_size=POST_BODY_LIMIT,
    responses={
        200: {"description": "Публикация обновлена"},
        401: SESSION_REQUIRED,
        403: {"description": "Публикация принадлежит другому участнику"},
        404: {"description": "Публикация, альбом или вложение не найдены"},
        413: {"description": "Слишком большой JSON публикации"},
        415: {"description": "Ожидается application/json"},
        422: {"description": "Некорректный JSON или состав публикации"},
    },
)
async def update_post(
    post_id: UUID,
    account: CurrentAccountDep,
    service: PostsServiceDep,
    payload: PostEdit,
) -> PostDetailResponse:
    post = await service.edit(post_id, account.id, **payload.changes())
    return PostDetailResponse.model_validate(post)


@router.put(
    "/{post_id}/pin",
    status_code=204,
    response_class=Response,
    dependencies=[Depends(get_current_account)],
    max_body_size=1024,
    responses={
        413: {"description": "Слишком большое тело запроса"},
        204: {"description": "Закрепление публикации обновлено"},
        401: SESSION_REQUIRED,
        404: {"description": "Публикация не найдена"},
    },
)
async def set_post_pin(
    post_id: UUID,
    payload: PostPinUpdate,
    service: PostsServiceDep,
) -> None:
    await service.set_pin(post_id, enabled=payload.enabled)


@router.delete(
    "/{post_id}",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Публикация удалена без возможности восстановления"},
        401: SESSION_REQUIRED,
        403: {"description": "Публикация принадлежит другому участнику"},
        404: {"description": "Публикация не найдена"},
    },
)
async def delete_post(
    post_id: UUID, account: CurrentAccountDep, service: PostsServiceDep
) -> None:
    await service.delete(post_id, account.id)
