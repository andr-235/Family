from fastapi import APIRouter, HTTPException, Response

from app.api.dependencies import AuthServiceDep, BearerCredentials, invalid_session
from app.schemas.auth import LoginRequest, LoginResponse

router = APIRouter(prefix="/api/v1/auth")


@router.post(
    "/login",
    responses={401: {"description": "Неверный логин или пароль"}},
)
async def sign_in(
    payload: LoginRequest,
    response: Response,
    service: AuthServiceDep,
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
    credentials: BearerCredentials,
    service: AuthServiceDep,
) -> Response:
    if not await service.logout(credentials.credentials):
        raise invalid_session()
    return Response(status_code=204)
