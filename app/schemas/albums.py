from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, StringConstraints


class AlbumName(BaseModel):
    name: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00]+$"
        ),
    ]


class AlbumResponse(BaseModel):
    id: UUID
    name: str


class AlbumCover(BaseModel):
    post_id: UUID
    photo_id: UUID


class AlbumListItem(AlbumResponse):
    cover: AlbumCover | None


class AlbumAssignment(BaseModel):
    album_id: UUID | None
