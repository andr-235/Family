from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Response

from app.api.dependencies import AlbumsServiceDep, CurrentAccountDep, PostsServiceDep
from app.api.headers import PRIVATE_NO_STORE
from app.api.posts import _post_response
from app.schemas.albums import (
    AlbumAssignment,
    AlbumCandidate,
    AlbumCandidatesResponse,
    AlbumCover,
    AlbumCoverChange,
    AlbumListItem,
    AlbumName,
    AlbumPostsAdd,
    AlbumResponse,
)
from app.schemas.pagination import next_offset_for
from app.schemas.posts import FeedResponse

router = APIRouter(prefix="/api/v1", tags=["albums"])


@router.get("/albums")
async def list_albums(
    _account: CurrentAccountDep, service: AlbumsServiceDep, response: Response
) -> list[AlbumListItem]:
    albums = await service.list()
    response.headers.update(PRIVATE_NO_STORE)
    return [
        AlbumListItem(
            id=album.id,
            name=album.name,
            cover=AlbumCover(post_id=post_id, photo_id=photo_id)
            if post_id is not None and photo_id is not None
            else None,
        )
        for album, post_id, photo_id in albums
    ]


@router.post("/albums", status_code=201, max_body_size=4 * 1024)
async def create_album(
    payload: AlbumName,
    _account: CurrentAccountDep,
    service: AlbumsServiceDep,
    response: Response,
) -> AlbumResponse:
    album = await service.create(payload.name)
    response.headers.update(PRIVATE_NO_STORE)
    return AlbumResponse(id=album.id, name=album.name)


@router.patch("/albums/{album_id}", max_body_size=4 * 1024)
async def rename_album(
    album_id: UUID,
    payload: AlbumName,
    _account: CurrentAccountDep,
    service: AlbumsServiceDep,
    response: Response,
) -> AlbumResponse:
    album = await service.rename(album_id, payload.name)
    response.headers.update(PRIVATE_NO_STORE)
    return AlbumResponse(id=album.id, name=album.name)


@router.delete("/albums/{album_id}", status_code=204)
async def delete_album(
    album_id: UUID, _account: CurrentAccountDep, service: AlbumsServiceDep
) -> Response:
    await service.delete(album_id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.get("/albums/{album_id}/posts")
async def list_album_posts(
    album_id: UUID,
    account: CurrentAccountDep,
    service: AlbumsServiceDep,
    posts_service: PostsServiceDep,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> FeedResponse:
    posts = await service.posts(album_id, limit + 1, offset)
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


@router.put("/albums/{album_id}/cover", status_code=204, max_body_size=4 * 1024)
async def set_album_cover(
    album_id: UUID,
    payload: AlbumCoverChange,
    _account: CurrentAccountDep,
    service: AlbumsServiceDep,
) -> Response:
    await service.set_cover(album_id, payload.photo_id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.get("/albums/{album_id}/candidates")
async def list_album_candidates(
    album_id: UUID,
    account: CurrentAccountDep,
    service: AlbumsServiceDep,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AlbumCandidatesResponse:
    rows = await service.candidates(album_id, account.id, limit + 1, offset)
    next_offset = next_offset_for(offset, limit, len(rows))
    response.headers.update(PRIVATE_NO_STORE)
    return AlbumCandidatesResponse(
        items=[
            AlbumCandidate(
                id=post.id,
                text=post.text,
                created_at=post.created_at,
                cover=AlbumCover(post_id=post.id, photo_id=post.photos[0].id)
                if post.photos
                else None,
                album=AlbumResponse(id=album.id, name=album.name)
                if album is not None
                else None,
            )
            for post, album in rows[:limit]
        ],
        limit=limit,
        offset=offset,
        next_offset=next_offset,
    )


@router.post("/albums/{album_id}/posts", status_code=204, max_body_size=4 * 1024)
async def add_album_posts(
    album_id: UUID,
    payload: AlbumPostsAdd,
    account: CurrentAccountDep,
    service: AlbumsServiceDep,
) -> Response:
    await service.add_posts(album_id, account.id, payload.post_ids)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.get("/posts/{post_id}/album")
async def get_post_album(
    post_id: UUID,
    account: CurrentAccountDep,
    service: AlbumsServiceDep,
    response: Response,
) -> AlbumAssignment:
    album_id = await service.get_assignment(post_id, account.id)
    response.headers.update(PRIVATE_NO_STORE)
    return AlbumAssignment(album_id=album_id)


@router.put("/posts/{post_id}/album", status_code=204, max_body_size=4 * 1024)
async def set_post_album(
    post_id: UUID,
    payload: AlbumAssignment,
    account: CurrentAccountDep,
    service: AlbumsServiceDep,
) -> Response:
    await service.set_assignment(post_id, account.id, payload.album_id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)
