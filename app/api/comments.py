from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from app.infrastructure.http.dependencies import (
    CommentsServiceDep,
    CurrentAccountDep,
    get_current_account,
)
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.schemas.comments import (
    CommentCreate,
    CommentEdit,
    CommentListQuery,
    CommentResponse,
    CommentsPage,
)

router = APIRouter(
    prefix="/comments",
    tags=["comments"],
)


@router.get(
    "",
    dependencies=[Depends(get_current_account)],
    responses={
        200: {"description": "Комментарии публикации"},
        401: SESSION_REQUIRED,
        404: {"description": "Публикация не найдена"},
    },
)
async def list_comments(
    service: CommentsServiceDep,
    query: Annotated[CommentListQuery, Query()],
) -> CommentsPage:
    comments, next_offset = await service.list(query.post_id, query.limit, query.offset)
    return CommentsPage(
        items=[CommentResponse.model_validate(comment) for comment in comments],
        limit=query.limit,
        offset=query.offset,
        next_offset=next_offset,
    )


@router.post(
    "",
    status_code=201,
    max_body_size=16 * 1024,
    responses={
        201: {"description": "Комментарий создан"},
        401: SESSION_REQUIRED,
        404: {"description": "Публикация или исходный комментарий не найдены"},
        413: {"description": "Слишком большое тело запроса"},
    },
)
async def create_comment(
    payload: CommentCreate,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
) -> CommentResponse:
    comment = await service.create(
        payload.post_id, account.id, payload.text, reply_to_id=payload.reply_to_id
    )
    return CommentResponse.model_validate(comment)


@router.patch(
    "/{comment_id}",
    name="edit_comment",
    max_body_size=16 * 1024,
    responses={
        200: {"description": "Комментарий обновлён"},
        401: SESSION_REQUIRED,
        403: {"description": "Комментарий принадлежит другому участнику"},
        404: {"description": "Публикация или комментарий не найдены"},
        413: {"description": "Слишком большое тело запроса"},
    },
)
async def update_comment(
    comment_id: UUID,
    payload: CommentEdit,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
) -> CommentResponse:
    comment = await service.edit(comment_id, account.id, payload.text)
    return CommentResponse.model_validate(comment)


@router.put(
    "/{comment_id}/read",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Комментарии отмечены прочитанными"},
        401: SESSION_REQUIRED,
        404: {"description": "Публикация или комментарий не найдены"},
    },
)
async def mark_comments_read(
    comment_id: UUID,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
) -> None:
    await service.mark_read(comment_id, account.id)


@router.delete(
    "/{comment_id}",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Комментарий удалён"},
        401: SESSION_REQUIRED,
        403: {"description": "Комментарий принадлежит другому участнику"},
        404: {"description": "Публикация или комментарий не найдены"},
    },
)
async def delete_comment(
    comment_id: UUID,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
) -> None:
    await service.delete(comment_id, account.id)
