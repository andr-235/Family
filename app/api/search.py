from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from app.api.dependencies import CurrentAccountDep, DbSessionDep
from app.api.headers import PRIVATE_NO_STORE
from app.repositories.search import SearchRepository
from app.schemas.search import SearchPage, SearchQuery
from app.services.search import SearchService

router = APIRouter(prefix="/api/v1/search", tags=["search"])


def get_search_service(session: DbSessionDep) -> SearchService:
    return SearchService(SearchRepository(session))


SearchServiceDep = Annotated[SearchService, Depends(get_search_service)]


@router.get("/posts")
async def search_posts(
    filters: Annotated[SearchQuery, Query()],
    _account: CurrentAccountDep,
    service: SearchServiceDep,
    response: Response,
) -> SearchPage:
    response.headers.update(PRIVATE_NO_STORE)
    return await service.search(filters)
