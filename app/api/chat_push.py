from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from app.infrastructure.http.dependencies import (
    BearerCredentials,
    ChatPushDep,
    get_current_account,
)
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.schemas.chat_push import PushPresence, PushStatus, PushSubscriptionInput
from app.services.chat_push import ChatPushService

router = APIRouter(
    prefix="/chat/push", tags=["chat"], dependencies=[Depends(get_current_account)]
)


async def require_push(service: ChatPushDep) -> ChatPushService:
    if service is None:
        raise HTTPException(503, "Push-уведомления не настроены.")
    return service


ConfiguredPush = Annotated[ChatPushService, Depends(require_push)]


@router.get(
    "",
    responses={
        200: {"description": "Настройка уведомлений устройства"},
        401: SESSION_REQUIRED,
    },
)
async def get_push_status(
    credentials: BearerCredentials, service: ChatPushDep
) -> PushStatus:
    return (
        await service.status(credentials.credentials)
        if service is not None
        else PushStatus()
    )


@router.put(
    "",
    status_code=204,
    response_class=Response,
    max_body_size=4096,
    responses={
        204: {"description": "Подписка сохранена"},
        401: SESSION_REQUIRED,
        503: {"description": "Уведомления выключены на сервере"},
    },
)
async def register_push(
    payload: PushSubscriptionInput,
    credentials: BearerCredentials,
    service: ConfiguredPush,
) -> None:
    await service.register(credentials.credentials, payload)


@router.delete(
    "",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Подписка удалена"},
        401: SESSION_REQUIRED,
        503: {"description": "Уведомления выключены на сервере"},
    },
)
async def remove_push(credentials: BearerCredentials, service: ConfiguredPush) -> None:
    await service.remove(credentials.credentials)


@router.put(
    "/presence",
    status_code=204,
    response_class=Response,
    max_body_size=128,
    responses={
        204: {"description": "Видимость чата обновлена"},
        401: SESSION_REQUIRED,
        503: {"description": "Уведомления выключены на сервере"},
    },
)
async def update_push_presence(
    payload: PushPresence, credentials: BearerCredentials, service: ConfiguredPush
) -> None:
    await service.presence(credentials.credentials, payload.visible)
