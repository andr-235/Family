from fastapi import APIRouter, HTTPException, Request, Response

from app.api.dependencies import InvitationsServiceDep, OwnerAccountDep
from app.api.headers import PRIVATE_NO_STORE
from app.schemas.accounts import AccountResponse
from app.schemas.invitations import InvitationAccept, InvitationResponse
from app.services.errors import InvalidInvitationError, InvitationConflictError

router = APIRouter(prefix="/api/v1/invitations")


@router.post(
    "",
    status_code=201,
    responses={
        401: {"description": "Нет действующей сессии"},
        403: {"description": "Нужны права владельца"},
        409: {"description": "Место участника уже занято"},
    },
)
async def issue_invitation(
    owner: OwnerAccountDep,
    service: InvitationsServiceDep,
    request: Request,
    response: Response,
) -> InvitationResponse:
    try:
        token, expires_at = await service.issue(owner.id)
    except InvitationConflictError:
        raise HTTPException(409, "Место участника уже занято.") from None

    response.headers["Cache-Control"] = "no-store"
    origin = request.app.state.invitation_public_origin
    return InvitationResponse(
        invite_url=f"{origin}/invite#token={token}", expires_at=expires_at
    )


@router.post(
    "/accept",
    status_code=201,
    responses={
        400: {"description": "Недействительное приглашение"},
        409: {"description": "Логин или место участника уже заняты"},
    },
)
async def accept_invitation(
    payload: InvitationAccept, service: InvitationsServiceDep, response: Response
) -> AccountResponse:
    try:
        account = await service.accept(
            payload.token.get_secret_value(),
            payload.login,
            payload.password.get_secret_value(),
        )
    except InvalidInvitationError:
        raise HTTPException(400, "Недействительное приглашение.") from None
    except InvitationConflictError:
        raise HTTPException(409, "Логин или место участника уже заняты.") from None

    response.headers.update(PRIVATE_NO_STORE)
    return AccountResponse.model_validate(account, from_attributes=True)
