from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.core.utils.credentials import normalize_login
from app.core.utils.passwords import hash_password
from app.core.utils.tokens import generate_token, hash_token
from app.models.account import Account
from app.models.invitation import Invitation
from app.repositories.accounts import AccountsRepository
from app.repositories.invitations import InvitationsRepository
from app.services.errors import (
    InvalidInvitationError,
    InvitationConflictError,
    InvitationSlotTakenError,
)


class InvitationsService:
    def __init__(
        self,
        accounts: AccountsRepository,
        invitations: InvitationsRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
        *,
        public_origin: str,
    ) -> None:
        self._accounts = accounts
        self._invitations = invitations
        self._begin = begin
        self._public_origin = public_origin

    async def issue(self, owner_id: UUID) -> tuple[str, datetime]:
        async with self._begin():
            if await self._accounts.has_member():
                raise InvitationSlotTakenError

            token = generate_token()
            now = datetime.now(UTC)
            expires_at = now + timedelta(hours=24)
            self._invitations.add(
                Invitation(
                    created_by=owner_id,
                    token_hash=hash_token(token),
                    created_at=now,
                    expires_at=expires_at,
                )
            )
        return f"{self._public_origin}/invite#token={token}", expires_at

    async def accept(self, token: str, login: str, password: str) -> Account:
        async with self._begin():
            invitation = await self._invitations.get_for_update(hash_token(token))
            now = datetime.now(UTC)
            if (
                invitation is None
                or invitation.used_at is not None
                or invitation.expires_at <= now
            ):
                raise InvalidInvitationError

            password_hash = await hash_password(password)
            account = await self._accounts.create(
                normalize_login(login), password_hash, role="member"
            )
            if account is None:
                raise InvitationConflictError

            invitation.used_at = now
        return account
