from uuid import UUID

from fastapi import APIRouter, Response

from app.infrastructure.http.dependencies import CurrentAccountDep, LikesServiceDep
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.schemas.likes import PostLikeRequest

router = APIRouter(prefix="/likes", tags=["likes"])


@router.put(
    "/posts/{post_id}",
    name="set_like",
    status_code=204,
    response_class=Response,
    max_body_size=1024,
    responses={
        413: {"description": "Слишком большое тело запроса"},
        204: {"description": "Лайк установлен"},
        401: SESSION_REQUIRED,
        403: {"description": "Нельзя ставить лайки своим публикациям"},
        404: {"description": "Публикация не найдена"},
    },
)
async def set_post_like(
    post_id: UUID,
    payload: PostLikeRequest,
    account: CurrentAccountDep,
    service: LikesServiceDep,
) -> None:
    await service.change(post_id, account.id, payload.type)


@router.delete(
    "/posts/{post_id}",
    name="remove_like",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Лайк удалён"},
        401: SESSION_REQUIRED,
        403: {"description": "Нельзя менять лайки на своих публикациях"},
        404: {"description": "Публикация не найдена"},
    },
)
async def delete_post_like(
    post_id: UUID,
    account: CurrentAccountDep,
    service: LikesServiceDep,
) -> None:
    await service.change(post_id, account.id, None)
