from uuid import UUID

from fastapi import APIRouter, Response

from app.api.dependencies import CommentsServiceDep, CurrentAccountDep
from app.api.headers import PRIVATE_NO_STORE
from app.schemas.comments import CommentCreate, CommentEdit, CommentResponse

router = APIRouter(prefix="/api/v1/posts/{post_id}/comments", tags=["comments"])


@router.get("")
async def list_comments(
    post_id: UUID,
    _account: CurrentAccountDep,
    service: CommentsServiceDep,
    response: Response,
) -> list[CommentResponse]:
    comments = await service.list(post_id)
    response.headers.update(PRIVATE_NO_STORE)
    return [
        CommentResponse.model_validate(comment, from_attributes=True)
        for comment in comments
    ]


@router.post("", status_code=201, max_body_size=16 * 1024)
async def create_comment(
    post_id: UUID,
    payload: CommentCreate,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
    response: Response,
) -> CommentResponse:
    comment = await service.create(
        post_id, account.id, payload.text, reply_to_id=payload.reply_to_id
    )
    response.headers.update(PRIVATE_NO_STORE)
    return CommentResponse.model_validate(comment, from_attributes=True)


@router.patch("/{comment_id}", max_body_size=16 * 1024)
async def edit_comment(
    post_id: UUID,
    comment_id: UUID,
    payload: CommentEdit,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
    response: Response,
) -> CommentResponse:
    comment = await service.edit(post_id, comment_id, account.id, payload.text)
    response.headers.update(PRIVATE_NO_STORE)
    return CommentResponse.model_validate(comment, from_attributes=True)


@router.put("/{comment_id}/read", status_code=204)
async def mark_comments_read(
    post_id: UUID,
    comment_id: UUID,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
) -> Response:
    await service.mark_read(post_id, comment_id, account.id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.delete("/{comment_id}", status_code=204)
async def delete_comment(
    post_id: UUID,
    comment_id: UUID,
    account: CurrentAccountDep,
    service: CommentsServiceDep,
) -> Response:
    await service.delete(post_id, comment_id, account.id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)
