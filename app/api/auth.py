from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.api.dependencies import get_auth_service
from app.schemas.auth import LoginRequest, LoginResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/api/v1/auth")
bearer_auth = HTTPBearer()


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


@router.post(
    "/logout",
    status_code=204,
    response_class=Response,
    responses={401: {"description": "Нет действующей сессии"}},
)
async def sign_out(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer_auth)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> Response:
    if not await service.logout(credentials.credentials):
        raise HTTPException(
            status_code=401,
            detail="Нет действующей сессии",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Response(status_code=204)
