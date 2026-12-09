from typing import Literal

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get(
    "/health",
    name="health",
    responses={
        200: {"description": "Процесс отвечает"},
    },
)
async def get_health() -> dict[str, Literal["ok"]]:
    return {"status": "ok"}
