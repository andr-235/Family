from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import CurrentAccountDep, DbSessionDep
from app.api.headers import PRIVATE_NO_STORE
from app.repositories.whats_new import WhatsNewRepository
from app.schemas.whats_new import (
    MarkPostsSeen,
    NewPostItem,
    UnreadCommentItem,
    WhatsNewResponse,
)
from app.services.whats_new import WhatsNewService

router = APIRouter(prefix="/api/v1/me/whats-new", tags=["whats-new"])


async def get_whats_new_service(session: DbSessionDep) -> WhatsNewService:
    return WhatsNewService(WhatsNewRepository(session), session.begin)


WhatsNewServiceDep = Annotated[WhatsNewService, Depends(get_whats_new_service)]


@router.get("")
async def read_whats_new(
    account: CurrentAccountDep,
    service: WhatsNewServiceDep,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> WhatsNewResponse:
    posts, comments = await service.summary(account.id, limit)
    response.headers.update(PRIVATE_NO_STORE)
    return WhatsNewResponse(
        posts=[
            NewPostItem.model_validate(post, from_attributes=True) for post in posts
        ],
        comments=[
            UnreadCommentItem.model_validate(comment, from_attributes=True)
            for comment in comments
        ],
    )


@router.put("/posts-seen", status_code=204, max_body_size=1024)
async def mark_posts_seen(
    payload: MarkPostsSeen, account: CurrentAccountDep, service: WhatsNewServiceDep
) -> Response:
    await service.mark_posts_seen(account.id, payload.through_post_id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)
