from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Query, Response, WebSocket

from app.infrastructure.http.chat_socket import serve_chat_socket
from app.infrastructure.http.dependencies import (
    ChatPushDep,
    ChatServiceDep,
    CurrentAccountDep,
)
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.schemas.chat import (
    ChatEdit,
    ChatHistoryQuery,
    ChatMarkRead,
    ChatMessageResponse,
    ChatPageResponse,
    ChatSend,
    ChatStateResponse,
)

router = APIRouter(prefix="/chat", tags=["chat"])
MESSAGE_BODY_LIMIT = 64 * 1024
NOT_FOUND = {"description": "Сообщение или вложение недоступно"}
AUTHOR_ONLY = {"description": "Изменять сообщение может только автор"}
BODY_TOO_LARGE = {"description": "Слишком большое тело запроса"}


@router.websocket("/ws")
async def chat_websocket(socket: WebSocket) -> None:
    await serve_chat_socket(socket)


@router.get(
    "", responses={200: {"description": "Состояние чата"}, 401: SESSION_REQUIRED}
)
async def get_chat(
    account: CurrentAccountDep, service: ChatServiceDep
) -> ChatStateResponse:
    return ChatStateResponse.model_validate(await service.state(account.id))


@router.get(
    "/messages",
    responses={
        200: {"description": "Страница сообщений"},
        401: SESSION_REQUIRED,
        404: NOT_FOUND,
    },
)
async def list_chat_messages(
    account: CurrentAccountDep,
    service: ChatServiceDep,
    query: Annotated[ChatHistoryQuery, Query()],
) -> ChatPageResponse:
    page = await service.page(
        account.id,
        query.limit,
        before=query.before,
        after=query.after,
        around=query.around,
    )
    return ChatPageResponse.model_validate(page)


@router.post(
    "/messages",
    status_code=201,
    max_body_size=MESSAGE_BODY_LIMIT,
    responses={
        200: {
            "description": "Сообщение уже было отправлено",
            "model": ChatMessageResponse,
        },
        201: {"description": "Сообщение отправлено"},
        401: SESSION_REQUIRED,
        404: NOT_FOUND,
        409: {"description": "Идентификатор сообщения уже занят"},
        413: BODY_TOO_LARGE,
    },
)
async def send_chat_message(
    account: CurrentAccountDep,
    service: ChatServiceDep,
    payload: ChatSend,
    response: Response,
    background: BackgroundTasks,
    push: ChatPushDep,
) -> ChatMessageResponse:
    message, created = await service.send(
        payload.id, account.id, payload.text, payload.reply_to_id, payload.media_refs()
    )
    if not created:
        response.status_code = 200
    elif push is not None:
        background.add_task(push.notify, message.author_id, message.position)
    return ChatMessageResponse.model_validate(message)


@router.patch(
    "/messages/{message_id}",
    max_body_size=MESSAGE_BODY_LIMIT,
    responses={
        200: {"description": "Сообщение обновлено"},
        401: SESSION_REQUIRED,
        403: AUTHOR_ONLY,
        404: NOT_FOUND,
        413: BODY_TOO_LARGE,
    },
)
async def edit_chat_message(
    message_id: UUID,
    account: CurrentAccountDep,
    service: ChatServiceDep,
    payload: ChatEdit,
) -> ChatMessageResponse:
    fields = payload.model_fields_set
    message = await service.edit(
        message_id,
        account.id,
        text=payload.text,
        update_text="text" in fields,
        media=payload.media_refs() if "attachments" in fields else None,
    )
    return ChatMessageResponse.model_validate(message)


@router.delete(
    "/messages/{message_id}",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Сообщение удалено у обоих участников"},
        401: SESSION_REQUIRED,
        403: AUTHOR_ONLY,
        404: NOT_FOUND,
    },
)
async def delete_chat_message(
    message_id: UUID,
    account: CurrentAccountDep,
    service: ChatServiceDep,
) -> None:
    await service.delete(message_id, account.id)


@router.put(
    "/read",
    max_body_size=1024,
    responses={
        200: {"description": "Граница прочтения обновлена"},
        401: SESSION_REQUIRED,
        404: NOT_FOUND,
        413: BODY_TOO_LARGE,
    },
)
async def mark_chat_read(
    account: CurrentAccountDep,
    service: ChatServiceDep,
    payload: ChatMarkRead,
) -> ChatStateResponse:
    state = await service.mark_read(account.id, payload.through_message_id)
    return ChatStateResponse.model_validate(state)
