from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.infrastructure.http.headers import PRIVATE_NO_STORE
from app.infrastructure.photos.storage import InvalidPhotoError, PhotoTooLargeError
from app.infrastructure.video_storage import (
    InvalidVideoError,
    VideoProbeUnavailableError,
    VideoTooLargeError,
    VideoTooLongError,
)
from app.services.errors import (
    AlbumCoverUnavailableError,
    AlbumNotFoundError,
    ChatMessageConflictError,
    ChatMessageForbiddenError,
    ChatMessageNotFoundError,
    CommentForbiddenError,
    CommentNotFoundError,
    InvalidChatMessageError,
    InvalidCredentialsError,
    InvalidInvitationError,
    InvalidPostError,
    InvalidSessionError,
    InvitationConflictError,
    InvitationSlotTakenError,
    LoginRateLimitError,
    OwnPostLikeError,
    PostForbiddenError,
    PostNotFoundError,
    WrongCurrentPasswordError,
)
from app.services.photos import PhotoUploadLimitError, PhotoUploadNotFoundError
from app.services.videos import VideoNotFoundError, VideoUploadLimitError

SESSION_REQUIRED = {"description": "Нет действующей сессии"}


async def validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Do not echo request values: they can contain credentials.
    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


_service_errors = {
    InvalidInvitationError: (400, "Недействительное приглашение."),
    InvitationSlotTakenError: (409, "Место участника уже занято."),
    InvitationConflictError: (409, "Логин или место участника уже заняты."),
    InvalidCredentialsError: (401, "Неверный логин или пароль"),
    LoginRateLimitError: (429, "Слишком много попыток входа"),
    InvalidSessionError: (401, "Нет действующей сессии"),
    WrongCurrentPasswordError: (403, "Текущий пароль неверен."),
    VideoNotFoundError: (404, "Видео не найдено."),
    VideoUploadLimitError: (429, "Слишком много неприкреплённых видео."),
    PhotoUploadNotFoundError: (404, "Загруженное фото недоступно."),
    PhotoUploadLimitError: (429, "Слишком много неприкреплённых фотографий."),
    AlbumCoverUnavailableError: (404, "Фото недоступно в этом альбоме."),
    AlbumNotFoundError: (404, "Альбом не найден."),
    CommentForbiddenError: (
        403,
        "Только автор может изменить или удалить комментарий.",
    ),
    CommentNotFoundError: (404, "Комментарий не найден."),
    ChatMessageNotFoundError: (404, "Сообщение не найдено."),
    ChatMessageForbiddenError: (403, "Только автор может менять сообщение."),
    ChatMessageConflictError: (409, "Идентификатор сообщения уже занят."),
    InvalidChatMessageError: (422, "Добавь текст, фото или видео."),
    InvalidPostError: (422, "Некорректный состав публикации."),
    PostForbiddenError: (403, "Только автор может менять публикацию."),
    OwnPostLikeError: (403, "Нельзя поставить или убрать реакцию на свою запись."),
    PostNotFoundError: (404, "Публикация или фото не найдены."),
    PhotoTooLargeError: (413, "Фото больше 20 МБ."),
    InvalidPhotoError: (415, "Неподдерживаемое или повреждённое изображение."),
    VideoProbeUnavailableError: (503, "Проверка видео временно недоступна."),
    VideoTooLargeError: (413, "Видео больше 20 МБ."),
    VideoTooLongError: (422, "Видео длиннее 30 секунд."),
    InvalidVideoError: (415, "Неподдерживаемое или повреждённое видео."),
}


async def internal_server_error(_request: Request, _exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "Внутренняя ошибка сервера."},
        headers=PRIVATE_NO_STORE,
    )


def install_service_errors(app: FastAPI) -> None:
    for error in _service_errors:
        app.add_exception_handler(error, _service_error_response)


async def _service_error_response(_request: Request, exc: Exception) -> JSONResponse:
    status, detail = _service_errors[type(exc)]
    if isinstance(exc, InvalidPostError) and str(exc):
        detail = str(exc)
    headers = PRIVATE_NO_STORE.copy()
    if isinstance(exc, LoginRateLimitError):
        headers["Retry-After"] = str(exc.retry_after)
    elif isinstance(exc, InvalidSessionError):
        headers["WWW-Authenticate"] = "Bearer"
    content: dict[str, object] = {"detail": detail}
    if isinstance(exc, PhotoUploadNotFoundError) and exc.unavailable_ids:
        content["unavailable_photo_ids"] = [
            str(photo_id) for photo_id in exc.unavailable_ids
        ]
    if isinstance(exc, VideoNotFoundError) and exc.unavailable_id is not None:
        content["unavailable_video_id"] = str(exc.unavailable_id)
    return JSONResponse(
        status_code=status,
        content=content,
        headers=headers,
    )
