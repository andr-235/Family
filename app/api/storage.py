from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import CurrentAccountDep, DbSessionDep
from app.api.headers import PRIVATE_NO_STORE
from app.repositories.storage import StorageRepository
from app.schemas.storage import StorageUsageResponse
from app.services.storage import StorageService

router = APIRouter(prefix="/api/v1/storage", tags=["storage"])


async def get_storage_service(session: DbSessionDep) -> StorageService:
    return StorageService(StorageRepository(session))


StorageServiceDep = Annotated[StorageService, Depends(get_storage_service)]


@router.get("/usage")
async def get_storage_usage(
    _account: CurrentAccountDep, service: StorageServiceDep, response: Response
) -> StorageUsageResponse:
    usage = await service.usage()
    response.headers.update(PRIVATE_NO_STORE)
    return StorageUsageResponse(
        photos_bytes=usage.photos_bytes,
        videos_bytes=usage.videos_bytes,
        total_bytes=usage.total_bytes,
        pending_cleanup_bytes=usage.pending_cleanup_bytes,
    )
