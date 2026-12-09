from fastapi import APIRouter, HTTPException, Response

from app.api.dependencies import (
    AuthServiceDep,
    BearerCredentials,
    LoginLimiterDep,
    invalid_session,
)
from app.schemas.auth import LoginRequest, LoginResponse

router = APIRouter(prefix="/api/v1/auth")


@router.post(
    "/login",
    responses={
        401: {"description": "Неверный логин или пароль"},
        429: {
            "description": "Слишком много попыток входа",
            "headers": {"Retry-After": {"schema": {"type": "integer"}}},
        },
    },
)
async def sign_in(
    payload: LoginRequest,
    response: Response,
    service: AuthServiceDep,
    limiter: LoginLimiterDep,
) -> LoginResponse:
    if limiter is not None:
        retry_after = await limiter.retry_after(payload.login)
        if retry_after is not None:
            raise HTTPException(
                status_code=429,
                detail="Слишком много попыток входа",
                headers={"Retry-After": str(retry_after)},
            )

    result = await service.login(payload.login, payload.password.get_secret_value())
    if result is None:
        if limiter is not None:
            await limiter.record_failure(payload.login)
        raise HTTPException(
            status_code=401,
            detail="Неверный логин или пароль",
        )

    if limiter is not None:
        await limiter.reset(payload.login)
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
