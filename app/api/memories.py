from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from app.api.dependencies import CurrentAccountDep, PostsServiceDep
from app.api.headers import PRIVATE_NO_STORE
from app.api.posts import _post_response
from app.schemas.pagination import next_offset_for
from app.schemas.posts import FeedResponse

router = APIRouter(prefix="/api/v1/memories", tags=["memories"])


@router.get("")
async def list_memories(
    account: CurrentAccountDep,
    service: PostsServiceDep,
    response: Response,
    day: Annotated[str, Query(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FeedResponse:
    try:
        local_day = date.fromisoformat(day)
    except ValueError:
        raise HTTPException(
            422, "Некорректная дата.", headers=PRIVATE_NO_STORE
        ) from None
    posts = await service.memories(local_day, limit + 1, offset)
    next_offset = next_offset_for(offset, limit, len(posts))
    posts = posts[:limit]
    unread = await service.unread_comments(posts, account.id)
    response.headers.update(PRIVATE_NO_STORE)
    return FeedResponse(
        items=[_post_response(post, unread.get(post.id)) for post in posts],
        limit=limit,
        offset=offset,
        next_offset=next_offset,
    )
