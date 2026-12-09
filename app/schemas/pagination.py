from pydantic import BaseModel, computed_field


class OffsetPage(BaseModel):
    limit: int
    offset: int
    next_offset: int | None

    @computed_field
    @property
    def previous_offset(self) -> int | None:
        return max(0, self.offset - self.limit) if self.offset else None


def next_offset_for(offset: int, limit: int, fetched: int) -> int | None:
    return offset + limit if fetched > limit else None
