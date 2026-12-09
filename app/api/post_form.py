from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import date
from typing import BinaryIO, Literal
from uuid import UUID

from fastapi import HTTPException, Request
from pydantic import ValidationError
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.posts import ExistingPhoto, photo_order_adapter
from app.services.posts import MAX_PHOTOS


@asynccontextmanager
async def post_form(
    request: Request, *, editing: bool = False
) -> AsyncGenerator[
    tuple[
        str | None,
        date | Literal[""] | None,
        list[UUID | int] | None,
        list[BinaryIO],
        BinaryIO | None,
        bool,
    ]
]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
    if content_type.lower() != "multipart/form-data":
        raise HTTPException(422, "Ожидается multipart/form-data.")

    fields = {"text", "photos", "event_date", "video"}
    if editing:
        fields.update(("photo_order", "remove_video"))
    try:
        form = await request.form(
            max_files=MAX_PHOTOS + 1, max_fields=4 if editing else 2
        )
    except StarletteHTTPException as exc:
        if exc.status_code != 400:
            raise
        raise HTTPException(422, "Некорректная multipart-форма.") from None

    try:
        if set(form) - fields:
            raise HTTPException(422, "Неизвестное поле публикации.")
        text = _text_field(form, "text")
        event_date = _event_date(form)
        raw_order = _text_field(form, "photo_order")
        order = None
        if raw_order is not None:
            try:
                entries = photo_order_adapter.validate_json(raw_order)
            except ValidationError:
                raise HTTPException(422, "Некорректный порядок фотографий.") from None
            order = [
                item.id if isinstance(item, ExistingPhoto) else item.upload
                for item in entries
            ]

        uploads = []
        for item in form.getlist("photos"):
            if not isinstance(item, UploadFile):
                raise HTTPException(422, "Поле photos должно содержать файлы.")
            uploads.append(item.file)
        videos = form.getlist("video")
        video = None
        if videos:
            if len(videos) != 1 or not isinstance(videos[0], UploadFile):
                raise HTTPException(422, "Можно загрузить только одно видео.")
            video = videos[0].file
        remove_video = _text_field(form, "remove_video")
        if remove_video not in (None, "true") or (video is not None and remove_video):
            raise HTTPException(422, "Некорректное действие с видео.")
        yield text, event_date, order, uploads, video, remove_video == "true"
    finally:
        await form.close()


def _text_field(form: FormData, key: str) -> str | None:
    values = form.getlist(key)
    if not values:
        return None
    if len(values) != 1 or not isinstance(values[0], str):
        raise HTTPException(422, f"Поле {key} должно быть одной строкой.")
    return values[0]


def _event_date(form: FormData) -> date | Literal[""] | None:
    raw = _text_field(form, "event_date")
    if raw is None:
        return None
    if raw == "":
        return ""
    try:
        result = date.fromisoformat(raw)
        if result.isoformat() == raw:
            return result
    except ValueError:
        pass
    raise HTTPException(422, "Дата события должна быть в формате ГГГГ-ММ-ДД.")


def multipart_schema(*, editing: bool = False) -> dict:
    properties = {
        "text": {"type": "string"},
        "video": {"type": "string", "format": "binary"},
        "event_date": {
            "type": "string",
            "description": "ГГГГ-ММ-ДД; пустая строка сбрасывает дату.",
        },
        "photos": {
            "type": "array",
            "maxItems": MAX_PHOTOS,
            "items": {"type": "string", "format": "binary"},
        },
    }
    if editing:
        properties["remove_video"] = {"type": "string", "enum": ["true"]}
        properties["photo_order"] = {
            "type": "string",
            "description": 'JSON: [{"id":"<uuid>"},{"upload":0}]',
        }
    return {
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {"type": "object", "properties": properties}
                }
            },
        }
    }
