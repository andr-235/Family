from datetime import UTC

from app.repositories.search import SearchRepository
from app.schemas.pagination import next_offset_for
from app.schemas.search import MAX_SEARCH_OFFSET, SearchItem, SearchPage, SearchQuery


class SearchService:
    def __init__(self, repository: SearchRepository) -> None:
        self.repository = repository

    async def search(self, filters: SearchQuery) -> SearchPage:
        rows = await self.repository.find(
            terms=filters.q.split(),
            date_from=filters.date_from,
            date_to=filters.date_to,
            album_id=filters.album_id,
            limit=filters.limit + 1,
            offset=filters.offset,
        )
        next_offset = next_offset_for(filters.offset, filters.limit, len(rows))
        if next_offset is not None and next_offset > MAX_SEARCH_OFFSET:
            next_offset = None
        return SearchPage(
            items=[
                SearchItem(
                    id=post_id,
                    text=text,
                    event_date=event_date,
                    created_at=created_at.astimezone(UTC),
                )
                for post_id, text, event_date, created_at in rows[: filters.limit]
            ],
            limit=filters.limit,
            offset=filters.offset,
            has_more=next_offset is not None,
            next_offset=next_offset,
        )
