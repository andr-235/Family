from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response

from app.api.dependencies import get_auth_service
from app.schemas.auth import LoginRequest, LoginResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/api/v1/auth")


@router.post(
    "/login",
    responses={401: {"description": "Неверный логин или пароль"}},
)
async def sign_in(
    payload: LoginRequest,
    response: Response,
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> LoginResponse:
    result = await service.login(payload.login, payload.password.get_secret_value())
    if result is None:
        raise HTTPException(
            status_code=401,
            detail="Неверный логин или пароль",
        )

    token, expires_at = result
    response.headers["Cache-Control"] = "no-store"
    return LoginResponse(access_token=token, expires_at=expires_at)
