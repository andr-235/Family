from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, StrictInt, TypeAdapter


class ExistingPhoto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: UUID


class NewPhoto(BaseModel):
    model_config = ConfigDict(extra="forbid")

    upload: StrictInt


photo_order_adapter = TypeAdapter(list[ExistingPhoto | NewPhoto])


class PhotoResponse(BaseModel):
    id: UUID
    position: int
    url: str


class PostResponse(BaseModel):
    id: UUID
    author_id: UUID
    text: str | None
    created_at: AwareDatetime
    updated_at: AwareDatetime | None
    photos: list[PhotoResponse]


class FeedResponse(BaseModel):
    items: list[PostResponse]
    limit: int
    offset: int
