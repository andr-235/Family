MAX_OFFSET = 100_000


def next_offset_for(offset: int, limit: int, fetched: int) -> int | None:
    next_offset = offset + limit
    return next_offset if fetched > limit and next_offset <= MAX_OFFSET else None


def slice_offset_page[T](
    rows: list[T], limit: int, offset: int
) -> tuple[list[T], int | None]:
    return rows[:limit], next_offset_for(offset, limit, len(rows))
