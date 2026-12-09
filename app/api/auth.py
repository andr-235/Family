from fastapi import APIRouter, Response

from app.infrastructure.http.dependencies import AuthServiceDep, BearerCredentials
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.schemas.auth import (
    ActiveSessionResponse,
    ChangePasswordRequest,
    LoginRequest,
    LoginResponse,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/login",
    name="sign_in",
    max_body_size=16 * 1024,
    responses={
        413: {"description": "Слишком большое тело запроса"},
        200: {"description": "Выдан токен сессии"},
        401: {"description": "Неверный логин или пароль"},
        429: {
            "description": "Слишком много попыток входа",
            "headers": {"Retry-After": {"schema": {"type": "integer"}}},
        },
    },
)
async def login(
    payload: LoginRequest,
    service: AuthServiceDep,
) -> LoginResponse:
    token, expires_at = await service.login(
        payload.login, payload.password.get_secret_value()
    )
    return LoginResponse(access_token=token, expires_at=expires_at)


@router.post(
    "/logout",
    name="sign_out",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Текущая сессия отозвана"},
        401: {"description": "Нет действующей сессии"},
    },
)
async def logout(
    credentials: BearerCredentials,
    service: AuthServiceDep,
) -> None:
    await service.logout(credentials.credentials)


@router.get(
    "/sessions",
    name="read_sessions",
    responses={
        200: {"description": "Активные сессии аккаунта"},
        401: SESSION_REQUIRED,
    },
)
async def list_sessions(
    credentials: BearerCredentials, service: AuthServiceDep
) -> list[ActiveSessionResponse]:
    sessions = await service.active_sessions(credentials.credentials)
    return [ActiveSessionResponse.model_validate(session) for session in sessions]


@router.delete(
    "/sessions/others",
    name="sign_out_others",
    status_code=204,
    response_class=Response,
    responses={
        204: {"description": "Остальные сессии отозваны"},
        401: SESSION_REQUIRED,
    },
)
async def revoke_other_sessions(
    credentials: BearerCredentials, service: AuthServiceDep
) -> None:
    await service.revoke_other_sessions(credentials.credentials)


@router.patch(
    "/password",
    status_code=204,
    response_class=Response,
    max_body_size=16 * 1024,
    responses={
        204: {"description": "Пароль изменён"},
        401: SESSION_REQUIRED,
        403: {"description": "Текущий пароль неверен"},
        413: {"description": "Слишком большое тело запроса"},
    },
)
async def change_password(
    payload: ChangePasswordRequest,
    credentials: BearerCredentials,
    service: AuthServiceDep,
) -> None:
    await service.change_password(
        credentials.credentials,
        payload.current_password.get_secret_value(),
        payload.new_password.get_secret_value(),
    )
