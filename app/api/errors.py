from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.headers import PRIVATE_NO_STORE
from app.infrastructure.photo_storage import InvalidPhotoError, PhotoTooLargeError
from app.infrastructure.video_storage import (
    InvalidVideoError,
    VideoTooLargeError,
    VideoTooLongError,
)
from app.services.errors import (
    AlbumAssignmentConflictError,
    AlbumCoverUnavailableError,
    AlbumNotFoundError,
    CommentForbiddenError,
    CommentNotFoundError,
    InvalidPostError,
    OwnPostHeartError,
    PostAlreadyActiveError,
    PostForbiddenError,
    PostNotFoundError,
    PostRestoreExpiredError,
)


async def validation_error(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Do not echo request values: they can contain credentials.
    errors = [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


_post_errors = {
    AlbumAssignmentConflictError: (409, "Запись уже находится в другом альбоме."),
    AlbumCoverUnavailableError: (404, "Фото недоступно в этом альбоме."),
    AlbumNotFoundError: (404, "Альбом не найден."),
    CommentForbiddenError: (403, "Только автор может удалить комментарий."),
    CommentNotFoundError: (404, "Комментарий не найден."),
    InvalidPostError: (422, "Некорректный состав публикации."),
    PostForbiddenError: (403, "Только автор может менять публикацию."),
    OwnPostHeartError: (403, "Нельзя поставить или убрать реакцию на свою запись."),
    PostNotFoundError: (404, "Публикация или фото не найдены."),
    PostAlreadyActiveError: (409, "Публикация уже активна."),
    PostRestoreExpiredError: (410, "Срок восстановления истёк."),
    PhotoTooLargeError: (413, "Фото больше 20 МБ."),
    InvalidPhotoError: (415, "Неподдерживаемое или повреждённое изображение."),
    VideoTooLargeError: (413, "Видео больше 20 МБ."),
    VideoTooLongError: (422, "Видео длиннее 30 секунд."),
    InvalidVideoError: (415, "Неподдерживаемое или повреждённое видео."),
}


def install_post_errors(app: FastAPI) -> None:
    for error in _post_errors:
        app.add_exception_handler(error, _post_error_response)


async def _post_error_response(_request: Request, exc: Exception) -> JSONResponse:
    status, detail = _post_errors[type(exc)]
    if isinstance(exc, InvalidPostError) and str(exc):
        detail = str(exc)
    return JSONResponse(
        status_code=status,
        content={"detail": detail},
        headers=PRIVATE_NO_STORE,
    )
