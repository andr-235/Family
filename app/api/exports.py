from fastapi import APIRouter

from app.infrastructure.http.dependencies import FamilyZipDep
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.infrastructure.http.file_responses import ZIP_RESPONSES, ZipResponse

router = APIRouter(tags=["exports"])


@router.get(
    "/export.zip",
    name="family_zip",
    response_class=ZipResponse,
    responses={
        **ZIP_RESPONSES,
        401: SESSION_REQUIRED,
        403: {"description": "Нужны права владельца"},
    },
)
async def download_family_zip(archive: FamilyZipDep) -> ZipResponse:
    return archive
