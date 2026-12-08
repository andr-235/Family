from fastapi import APIRouter, Response

from app.api.dependencies import CurrentAccountDep
from app.schemas.accounts import AccountResponse

router = APIRouter(prefix="/api/v1")


@router.get("/me", responses={401: {"description": "Нет действующей сессии"}})
async def read_me(account: CurrentAccountDep, response: Response) -> AccountResponse:
    response.headers["Cache-Control"] = "private, no-store"
    return AccountResponse.model_validate(account, from_attributes=True)
