from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response

from app.api.dependencies import CurrentAccountDep, ProfilesServiceDep
from app.api.headers import PRIVATE_NO_STORE
from app.schemas.profiles import ProfileName, ProfileResponse

router = APIRouter(prefix="/api/v1", tags=["profiles"])

MAX_AVATAR_BYTES = 2 * 1024 * 1024


@router.get("/profiles")
async def list_profiles(
    _account: CurrentAccountDep, service: ProfilesServiceDep, response: Response
) -> list[ProfileResponse]:
    profiles = await service.list()
    response.headers.update(PRIVATE_NO_STORE)
    return [
        ProfileResponse(id=account_id, display_name=name, avatar_revision=revision)
        for account_id, name, revision in profiles
    ]


@router.patch("/me/profile", status_code=204, max_body_size=4 * 1024)
async def set_display_name(
    payload: ProfileName, account: CurrentAccountDep, service: ProfilesServiceDep
) -> Response:
    await service.rename(account.id, payload.display_name)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.put("/me/avatar", status_code=204, max_body_size=MAX_AVATAR_BYTES)
async def upload_avatar(
    request: Request, account: CurrentAccountDep, service: ProfilesServiceDep
) -> Response:
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_AVATAR_BYTES:
            raise HTTPException(413, "Аватар больше 2 МиБ.", headers=PRIVATE_NO_STORE)
        data.extend(chunk)
    await service.upload_avatar(account.id, bytes(data))
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.delete("/me/avatar", status_code=204)
async def delete_avatar(
    account: CurrentAccountDep, service: ProfilesServiceDep
) -> Response:
    await service.clear_avatar(account.id)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.get("/profiles/{account_id}/avatar/{revision}")
async def get_avatar(
    account_id: UUID,
    revision: UUID,
    _account: CurrentAccountDep,
    service: ProfilesServiceDep,
) -> Response:
    content = await service.avatar(account_id, revision)
    if content is None:
        raise HTTPException(404, "Аватар не найден.", headers=PRIVATE_NO_STORE)
    return Response(
        content,
        media_type="image/jpeg",
        headers={**PRIVATE_NO_STORE, "X-Content-Type-Options": "nosniff"},
    )
