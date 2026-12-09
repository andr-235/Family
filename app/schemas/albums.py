from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from app.schemas.pagination import OffsetPage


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


class AlbumCoverChange(BaseModel):
    photo_id: UUID | None


class AlbumCandidate(BaseModel):
    id: UUID
    text: str | None
    created_at: AwareDatetime
    album: AlbumResponse | None
    cover: AlbumCover | None


class AlbumCandidatesResponse(OffsetPage):
    items: list[AlbumCandidate]


class AlbumPostsAdd(BaseModel):
    post_ids: Annotated[list[UUID], Field(min_length=1, max_length=50)]


class AlbumAssignment(BaseModel):
    album_id: UUID | None
