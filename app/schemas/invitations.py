from pydantic import AwareDatetime, BaseModel, SecretStr

from app.schemas.accounts import AccountCreate


class InvitationAccept(AccountCreate):
    token: SecretStr


class InvitationResponse(BaseModel):
    invite_url: str
    expires_at: AwareDatetime
