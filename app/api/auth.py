from fastapi import APIRouter, HTTPException, Response

from app.api.dependencies import (
    AuthServiceDep,
    BearerCredentials,
    LoginLimiterDep,
    invalid_session,
)
from app.api.headers import PRIVATE_NO_STORE
from app.schemas.auth import (
    ActiveSessionResponse,
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
)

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


@router.get("/sessions")
async def read_sessions(
    credentials: BearerCredentials, service: AuthServiceDep, response: Response
) -> list[ActiveSessionResponse]:
    active = await service.active_sessions(credentials.credentials)
    if active is None:
        raise invalid_session()
    current_id, sessions = active
    response.headers.update(PRIVATE_NO_STORE)
    return [
        ActiveSessionResponse(
            id=session_id,
            created_at=created,
            expires_at=expires,
            current=session_id == current_id,
        )
        for session_id, created, expires in sessions
    ]


@router.delete("/sessions/others", status_code=204)
async def sign_out_others(
    credentials: BearerCredentials, service: AuthServiceDep
) -> Response:
    if not await service.revoke_other_sessions(credentials.credentials):
        raise invalid_session()
    return Response(status_code=204, headers=PRIVATE_NO_STORE)


@router.patch("/password", status_code=204, max_body_size=16 * 1024)
async def change_password(
    payload: ChangePasswordRequest,
    credentials: BearerCredentials,
    service: AuthServiceDep,
) -> Response:
    result = await service.change_password(
        credentials.credentials,
        payload.current_password.get_secret_value(),
        payload.new_password.get_secret_value(),
    )
    if result == "invalid_session":
        raise invalid_session()
    if result == "wrong_password":
        raise HTTPException(403, "Текущий пароль неверен.", headers=PRIVATE_NO_STORE)
    return Response(status_code=204, headers=PRIVATE_NO_STORE)
