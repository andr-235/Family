from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.api.dependencies import CurrentAccountDep, FavoritesServiceDep, PostsServiceDep
from app.api.headers import PRIVATE_NO_STORE
from app.api.posts import _post_response
from app.schemas.pagination import next_offset_for
from app.schemas.posts import FeedResponse

router = APIRouter(prefix="/api/v1/me/favorites", tags=["favorites"])


@router.get("")
async def list_favorites(
    account: CurrentAccountDep,
    service: FavoritesServiceDep,
    posts_service: PostsServiceDep,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FeedResponse:
    posts = await service.list(account.id, limit + 1, offset)
    next_offset = next_offset_for(offset, limit, len(posts))
    posts = posts[:limit]
    unread = await posts_service.unread_comments(posts, account.id)
    response.headers.update(PRIVATE_NO_STORE)
    return FeedResponse(
        items=[_post_response(post, unread.get(post.id)) for post in posts],
        limit=limit,
        offset=offset,
        next_offset=next_offset,
    )


@router.get("/state")
async def favorite_state(
    account: CurrentAccountDep,
    service: FavoritesServiceDep,
    response: Response,
    post_id: Annotated[list[UUID], Query(min_length=1, max_length=50)],
) -> list[UUID]:
    response.headers.update(PRIVATE_NO_STORE)
    return await service.state(account.id, post_id)


@router.put("/{post_id}", status_code=204)
async def save_favorite(
    post_id: UUID, account: CurrentAccountDep, service: FavoritesServiceDep
) -> Response:
    await service.save(account.id, post_id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.delete("/{post_id}", status_code=204)
async def remove_favorite(
    post_id: UUID, account: CurrentAccountDep, service: FavoritesServiceDep
) -> Response:
    await service.remove(account.id, post_id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)
