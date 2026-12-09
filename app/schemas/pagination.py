from pydantic import BaseModel, Field, computed_field

from app.core.utils.pagination import MAX_OFFSET


class OffsetQuery(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=MAX_OFFSET)


class OffsetPage(BaseModel):
    limit: int
    offset: int
    next_offset: int | None

    @computed_field
    @property
    def previous_offset(self) -> int | None:
        return max(0, self.offset - self.limit) if self.offset else None
