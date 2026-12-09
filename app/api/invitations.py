from fastapi import APIRouter

from app.infrastructure.http.dependencies import InvitationsServiceDep, OwnerAccountDep
from app.infrastructure.http.errors import SESSION_REQUIRED
from app.schemas.accounts import AccountResponse
from app.schemas.invitations import InvitationAccept, InvitationResponse

router = APIRouter(prefix="/invitations", tags=["invitations"])


@router.post(
    "",
    name="issue_invitation",
    status_code=201,
    responses={
        201: {"description": "Одноразовая ссылка создана"},
        401: SESSION_REQUIRED,
        403: {"description": "Нужны права владельца"},
        409: {"description": "Место участника уже занято"},
    },
)
async def create_invitation(
    owner: OwnerAccountDep,
    service: InvitationsServiceDep,
) -> InvitationResponse:
    invite_url, expires_at = await service.issue(owner.id)
    return InvitationResponse(invite_url=invite_url, expires_at=expires_at)


@router.post(
    "/accept",
    status_code=201,
    max_body_size=16 * 1024,
    responses={
        413: {"description": "Слишком большое тело запроса"},
        201: {"description": "Аккаунт участника создан"},
        400: {"description": "Недействительное приглашение"},
        409: {"description": "Логин или место участника уже заняты"},
    },
)
async def accept_invitation(
    payload: InvitationAccept, service: InvitationsServiceDep
) -> AccountResponse:
    account = await service.accept(
        payload.token.get_secret_value(),
        payload.login,
        payload.password.get_secret_value(),
    )
    return AccountResponse.model_validate(account)
