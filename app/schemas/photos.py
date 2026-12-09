from typing import Literal
from uuid import UUID

from fastapi import UploadFile
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from app.schemas.pagination import OffsetQuery

PhotoVariant = Literal["original", "preview", "display"]


class PhotoUploadForm(BaseModel):
    file: UploadFile


class PhotoUploadResponse(BaseModel):
    photo_id: UUID
    expires_at: AwareDatetime


class PhotoResponse(BaseModel):
    id: UUID
    position: int
    url: str
    sha256: str | None = None
    content_type: str


class PhotoQuery(BaseModel):
    variant: PhotoVariant = "original"


class PhotoArchiveQuery(OffsetQuery):
    month: str | None = Field(default=None, pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")


class PhotoZipRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    post_id: UUID | None = None
    album_id: UUID | None = None
    photo_ids: list[UUID] | None = Field(default=None, min_length=1, max_length=20)

    @model_validator(mode="after")
    def one_source(self) -> "PhotoZipRequest":
        if len(self.model_fields_set) != 1 or all(
            field is None for field in (self.post_id, self.album_id, self.photo_ids)
        ):
            raise ValueError(
                "Укажи ровно один источник: post_id, album_id или photo_ids."
            )
        return self

    @field_validator("photo_ids")
    @classmethod
    def unique_photo_ids(cls, photo_ids: list[UUID] | None) -> list[UUID] | None:
        if photo_ids is not None and len(set(photo_ids)) != len(photo_ids):
            raise ValueError("Фотографии не должны повторяться.")
        return photo_ids
