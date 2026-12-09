from typing import Annotated, Self, TypedDict
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

AlbumTitle = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00]+$"
    ),
]


class AlbumName(BaseModel):
    name: AlbumTitle


class AlbumChanges(TypedDict):
    name: str | None
    cover_photo_id: UUID | None
    update_cover: bool


class AlbumUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: AlbumTitle = Field(default_factory=str)
    cover_photo_id: UUID | None = None

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Укажи название или обложку альбома.")
        return self

    def changes(self) -> AlbumChanges:
        fields = self.model_fields_set
        return {
            "name": self.name if "name" in fields else None,
            "cover_photo_id": self.cover_photo_id,
            "update_cover": "cover_photo_id" in fields,
        }


class AlbumResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str


class AlbumCover(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    post_id: UUID
    photo_id: UUID


class AlbumListItem(AlbumResponse):
    cover: AlbumCover | None
