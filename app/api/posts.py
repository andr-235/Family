from collections.abc import AsyncIterator, Iterator
from datetime import UTC
from tempfile import TemporaryFile
from typing import Annotated, BinaryIO, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import CurrentAccountDep, PostsServiceDep
from app.api.headers import PRIVATE_NO_STORE
from app.api.post_form import multipart_schema, post_form
from app.infrastructure.photo_preview import render_jpeg
from app.infrastructure.photo_storage import (
    IMAGE_TYPES,
    MAX_PHOTO_BYTES,
    InvalidPhotoError,
)
from app.infrastructure.video_storage import MAX_VIDEO_BYTES, VIDEO_TYPES
from app.models.post import Post
from app.schemas.albums import AlbumResponse
from app.schemas.pagination import next_offset_for
from app.schemas.posts import (
    CursorFeedResponse,
    FeedWithAlbumsResponse,
    PhotoResponse,
    PostResponse,
    VideoResponse,
)
from app.services.posts import MAX_PHOTOS

router = APIRouter(prefix="/api/v1/posts", tags=["posts"])
_upload_body_limit = MAX_PHOTOS * MAX_PHOTO_BYTES + MAX_VIDEO_BYTES + 3 * 1024 * 1024


@router.get("", response_model_exclude_unset=True)
async def list_posts(
    account: CurrentAccountDep,
    service: PostsServiceDep,
    response: Response,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    pin_first: bool = False,
    archive: bool = False,
    archive_month: Annotated[
        str | None, Query(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")
    ] = None,
    pagination: Literal["offset", "cursor"] = "offset",
    cursor: Annotated[
        str | None, Query(min_length=1, max_length=512, pattern=r"^[A-Za-z0-9_-]+$")
    ] = None,
) -> FeedWithAlbumsResponse | CursorFeedResponse:
    if (cursor is not None and pagination != "cursor") or (
        pagination == "cursor" and (offset or archive or archive_month)
    ):
        raise HTTPException(422, "Курсор доступен только для основной ленты.")

    next_cursor = None
    next_offset = None
    if archive:
        if archive_month and archive_month.startswith("0000-"):
            raise HTTPException(422, "Некорректный год фотоархива.")
        posts, digests = await service.archive(limit + 1, offset, month=archive_month)
        next_offset = next_offset_for(offset, limit, len(posts))
        posts = posts[:limit]
        unread = {}
    else:
        if pagination == "cursor":
            posts, next_cursor = await service.list_cursor(limit, cursor)
        else:
            posts = await service.list(limit + 1, offset, pin_first=pin_first)
            next_offset = next_offset_for(offset, limit, len(posts))
            posts = posts[:limit]
        digests = {}
        unread = await service.unread_comments(posts, account.id)
    albums = {} if archive else await service.albums_for_posts(posts)
    response.headers.update(PRIVATE_NO_STORE)
    items = [
        _post_response(post, unread.get(post.id), digests=digests) for post in posts
    ]
    result = (
        CursorFeedResponse(items=items, limit=limit, next_cursor=next_cursor)
        if pagination == "cursor"
        else FeedWithAlbumsResponse(
            items=items, limit=limit, offset=offset, next_offset=next_offset
        )
    )
    if albums:
        result.albums_by_post = {
            post_id: AlbumResponse(id=album.id, name=album.name)
            for post_id, album in albums.items()
        }
    return result


@router.post(
    "",
    status_code=201,
    max_body_size=_upload_body_limit,
    openapi_extra=multipart_schema(),
)
async def publish_post(
    account: CurrentAccountDep,
    service: PostsServiceDep,
    request: Request,
    response: Response,
) -> PostResponse:
    async with post_form(request) as (text, event_date, _order, files, video, _remove):
        post = await service.create(
            account.id, text, files, event_date=event_date or None, video=video
        )
    response.headers.update(PRIVATE_NO_STORE)
    return _post_response(post)


@router.get("/{post_id}")
async def get_post(
    post_id: UUID,
    account: CurrentAccountDep,
    service: PostsServiceDep,
    response: Response,
) -> PostResponse:
    post = await service.get(post_id)
    unread = await service.unread_comments([post], account.id)
    response.headers.update(PRIVATE_NO_STORE)
    return _post_response(post, unread.get(post.id))


@router.patch(
    "/{post_id}",
    max_body_size=_upload_body_limit,
    openapi_extra=multipart_schema(editing=True),
)
async def edit_post(
    post_id: UUID,
    account: CurrentAccountDep,
    service: PostsServiceDep,
    request: Request,
    response: Response,
) -> PostResponse:
    async with post_form(request, editing=True) as (
        text,
        event_date,
        order,
        files,
        video,
        remove_video,
    ):
        post = await service.edit(
            post_id,
            account.id,
            text,
            order,
            files,
            event_date=event_date,
            video=video,
            remove_video=remove_video,
        )
    unread = await service.unread_comments([post], account.id)
    response.headers.update(PRIVATE_NO_STORE)
    return _post_response(post, unread.get(post.id))


@router.put("/{post_id}/heart", status_code=204)
async def add_heart(
    post_id: UUID, account: CurrentAccountDep, service: PostsServiceDep
) -> Response:
    await service.set_heart(post_id, account.id, enabled=True)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.delete("/{post_id}/heart", status_code=204)
async def remove_heart(
    post_id: UUID, account: CurrentAccountDep, service: PostsServiceDep
) -> Response:
    await service.set_heart(post_id, account.id, enabled=False)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.put("/{post_id}/pin", status_code=204)
async def pin_post(
    post_id: UUID, _account: CurrentAccountDep, service: PostsServiceDep
) -> Response:
    await service.set_pin(post_id, enabled=True)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.delete("/{post_id}/pin", status_code=204)
async def unpin_post(
    post_id: UUID, _account: CurrentAccountDep, service: PostsServiceDep
) -> Response:
    await service.set_pin(post_id, enabled=False)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.delete("/{post_id}", status_code=204)
async def delete_post(
    post_id: UUID, account: CurrentAccountDep, service: PostsServiceDep
) -> Response:
    await service.delete(post_id, account.id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.post(
    "/{post_id}/restore",
    responses={
        404: {"description": "Публикация не найдена"},
        409: {"description": "Публикация уже активна"},
        410: {"description": "Срок восстановления истёк"},
    },
)
async def restore_post(
    post_id: UUID,
    account: CurrentAccountDep,
    service: PostsServiceDep,
    response: Response,
) -> PostResponse:
    post = await service.restore(post_id, account.id)
    unread = await service.unread_comments([post], account.id)
    response.headers.update(PRIVATE_NO_STORE)
    return _post_response(post, unread.get(post.id))


async def _open_photo_zip(
    post_id: UUID, _account: CurrentAccountDep, service: PostsServiceDep
) -> AsyncIterator[tuple[BinaryIO, int]]:
    with TemporaryFile("w+b") as output:
        size = await service.photo_zip(post_id, output)
        yield output, size


@router.get(
    "/{post_id}/photos.zip",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {
                "application/zip": {"schema": {"type": "string", "format": "binary"}}
            }
        },
        404: {"description": "Публикация или фото не найдены"},
    },
)
async def get_photo_zip(
    post_id: UUID,
    archive: Annotated[tuple[BinaryIO, int], Depends(_open_photo_zip, scope="request")],
) -> StreamingResponse:
    file, size = archive
    return StreamingResponse(
        _chunks(file),
        media_type="application/zip",
        headers={
            **PRIVATE_NO_STORE,
            "Content-Disposition": f'attachment; filename="family-{post_id}.zip"',
            "Content-Length": str(size),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/{post_id}/videos/{video_id}",
    response_class=FileResponse,
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in VIDEO_TYPES
            }
        },
        206: {"description": "Часть файла"},
        404: {"description": "Видео не найдено"},
        416: {"description": "Некорректный диапазон"},
    },
)
async def get_video(
    post_id: UUID, video_id: UUID, _account: CurrentAccountDep, service: PostsServiceDep
) -> FileResponse:
    path, content_type = await service.video(post_id, video_id)
    try:
        stat = await run_in_threadpool(path.stat)
    except FileNotFoundError:
        raise HTTPException(
            404, "Видео не найдено.", headers=PRIVATE_NO_STORE
        ) from None
    return FileResponse(
        path,
        media_type=content_type,
        stat_result=stat,
        headers={**PRIVATE_NO_STORE, "X-Content-Type-Options": "nosniff"},
    )


@router.get(
    "/{post_id}/photos/{photo_id}",
    response_class=StreamingResponse,
    responses={
        200: {
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in sorted({*IMAGE_TYPES.values(), "image/heic"})
            }
        }
    },
)
async def get_photo(
    post_id: UUID, photo_id: UUID, _account: CurrentAccountDep, service: PostsServiceDep
) -> StreamingResponse:
    path, content_type = await service.photo(post_id, photo_id)
    try:
        file = await run_in_threadpool(path.open, "rb")
    except FileNotFoundError:
        raise HTTPException(404, "Фото не найдено.", headers=PRIVATE_NO_STORE) from None
    return StreamingResponse(
        _chunks(file),
        media_type=content_type,
        headers={**PRIVATE_NO_STORE, "X-Content-Type-Options": "nosniff"},
        background=BackgroundTask(file.close),
    )


@router.get(
    "/{post_id}/photos/{photo_id}/preview",
    response_class=Response,
    responses={
        200: {
            "content": {
                "image/jpeg": {"schema": {"type": "string", "format": "binary"}}
            }
        }
    },
)
async def get_photo_preview(
    post_id: UUID, photo_id: UUID, _account: CurrentAccountDep, service: PostsServiceDep
) -> Response:
    return await _render_photo(post_id, photo_id, service, 800)


@router.get(
    "/{post_id}/photos/{photo_id}/display",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
async def get_photo_display(
    post_id: UUID, photo_id: UUID, _account: CurrentAccountDep, service: PostsServiceDep
) -> Response:
    return await _render_photo(post_id, photo_id, service, 2400)


async def _render_photo(
    post_id: UUID, photo_id: UUID, service: PostsServiceDep, max_edge: int
) -> Response:
    path, _ = await service.photo(post_id, photo_id)
    try:
        preview = await run_in_threadpool(render_jpeg, path, max_edge)
    except FileNotFoundError, InvalidPhotoError:
        raise HTTPException(404, "Фото не найдено.", headers=PRIVATE_NO_STORE) from None
    return Response(
        preview,
        media_type="image/jpeg",
        headers={**PRIVATE_NO_STORE, "X-Content-Type-Options": "nosniff"},
    )


def _chunks(file: BinaryIO) -> Iterator[bytes]:
    with file:
        while chunk := file.read(64 * 1024):
            yield chunk


def _post_response(
    post: Post,
    unread_comment_id: UUID | None = None,
    *,
    digests: dict[UUID, str] | None = None,
) -> PostResponse:
    return PostResponse(
        id=post.id,
        author_id=post.author_id,
        text=post.text,
        event_date=post.event_date,
        created_at=post.created_at.astimezone(UTC),
        updated_at=post.updated_at.astimezone(UTC)
        if post.updated_at is not None
        else None,
        hearted=post.hearted_by is not None,
        pinned=post.pinned is True,
        unread_comment_id=unread_comment_id,
        video=_video_response(post),
        photos=[
            PhotoResponse(
                id=photo.id,
                position=photo.position,
                content_type=photo.content_type,
                sha256=digests.get(photo.id, photo.sha256) if digests else photo.sha256,
                url=f"/api/v1/posts/{post.id}/photos/{photo.id}",
            )
            for photo in post.photos
        ],
    )


def _video_response(post: Post) -> VideoResponse | None:
    if (
        post.video_key is None
        or post.video_content_type is None
        or post.video_size_bytes is None
        or post.video_duration_ms is None
    ):
        return None
    return VideoResponse(
        id=post.video_key,
        url=f"/api/v1/posts/{post.id}/videos/{post.video_key}",
        content_type=post.video_content_type,
        size_bytes=post.video_size_bytes,
        duration_ms=post.video_duration_ms,
    )
