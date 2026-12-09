from datetime import UTC

from fastapi import APIRouter, Response

from app.api.dependencies import CurrentAccountDep, PostsServiceDep
from app.api.headers import PRIVATE_NO_STORE
from app.schemas.accounts import AccountResponse
from app.schemas.posts import DeletedPostResponse, DeletedPostsResponse
from app.services.posts import restore_deadline

router = APIRouter(prefix="/api/v1")


@router.get("/me", responses={401: {"description": "Нет действующей сессии"}})
async def read_me(account: CurrentAccountDep, response: Response) -> AccountResponse:
    response.headers.update(PRIVATE_NO_STORE)
    return AccountResponse.model_validate(account, from_attributes=True)


@router.get("/me/deleted-posts")
async def read_deleted_posts(
    account: CurrentAccountDep, service: PostsServiceDep, response: Response
) -> DeletedPostsResponse:
    posts = await service.list_deleted(account.id)
    items = []
    for post in posts:
        deleted_at = post.deleted_at
        assert deleted_at is not None
        items.append(
            DeletedPostResponse(
                id=post.id,
                text=post.text,
                deleted_at=deleted_at.astimezone(UTC),
                restore_until=restore_deadline(deleted_at),
                photo_count=len(post.photos),
            )
        )
    response.headers.update(PRIVATE_NO_STORE)
    return DeletedPostsResponse(items=items)
