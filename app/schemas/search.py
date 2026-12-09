import re
from datetime import date
from typing import Annotated, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.schemas.pagination import OffsetPage

MAX_SEARCH_OFFSET = 100_000


class SearchQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=120, pattern=r"^[^\x00]*$"),
    ] = ""
    date_from: date | None = None
    date_to: date | None = None
    album_id: UUID | None = None
    limit: int = Field(default=20, ge=1, le=50)
    offset: int = Field(default=0, ge=0, le=MAX_SEARCH_OFFSET)

    @field_validator("date_from", "date_to", mode="before")
    @classmethod
    def parse_iso_date(cls, value: object) -> date | None:
        if value is None or isinstance(value, date):
            return value
        if not isinstance(value, str) or not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
        ):
            raise ValueError("Укажи дату в формате ГГГГ-ММ-ДД.")
        return date.fromisoformat(value)

    @model_validator(mode="after")
    def check_filters(self) -> Self:
        if not (self.q or self.date_from or self.date_to or self.album_id):
            raise ValueError("Укажи слово, дату или альбом.")
        if len(self.q.split()) > 8:
            raise ValueError("Введи не больше восьми слов.")
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("Начало периода не может быть позже его окончания.")
        return self


class SearchItem(BaseModel):
    id: UUID
    text: str | None
    event_date: date | None
    created_at: AwareDatetime


class SearchPage(OffsetPage):
    items: list[SearchItem]
    has_more: bool
