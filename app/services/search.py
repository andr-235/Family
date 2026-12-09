from datetime import UTC

from app.repositories.search import SearchRepository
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
            has_more=(
                len(rows) > filters.limit
                and filters.offset + filters.limit <= MAX_SEARCH_OFFSET
            ),
        )
