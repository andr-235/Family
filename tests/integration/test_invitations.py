import asyncio
import os
from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase, skipUnless

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cli import create_owner
from app.core.db import create_session_factory, open_db_engine
from app.core.utils.passwords import verify_password
from app.core.utils.tokens import hash_token
from app.models.invitation import Invitation
from app.repositories.accounts import AccountsRepository
from app.repositories.invitations import InvitationsRepository
from app.repositories.sessions import SessionsRepository
from app.services.auth import AuthService
from app.services.errors import InvalidInvitationError, InvitationConflictError
from app.services.invitations import InvitationsService


def invitations_service(session: AsyncSession) -> InvitationsService:
    return InvitationsService(
        AccountsRepository(session), InvitationsRepository(session), session.begin
    )


@skipUnless(
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("POSTGRES_DB") == "family_ci",
    "Requires the disposable PostgreSQL service in GitHub Actions",
)
class InvitationsIntegrationTest(IsolatedAsyncioTestCase):
    async def test_conflict_keeps_invite_and_only_one_accept_wins(self) -> None:
        password = "disposable-ci-test-password"
        owner = await create_owner("owner", password)
        assert owner is not None
        self.assertIsNone(await create_owner("another-owner", password))

        async with open_db_engine() as engine:
            factory = create_session_factory(engine)

            async with factory() as session:
                auth = AuthService(
                    accounts=AccountsRepository(session),
                    sessions=SessionsRepository(session),
                    verify_password=verify_password,
                    begin=session.begin,
                    session_ttl=timedelta(hours=1),
                )
                self.assertIsNone(await auth.login("owner", "wrong"))
                self.assertIsNone(await auth.login("missing", password))
                result = await auth.login(" OWNER ", password)
                second = await auth.login("owner", password)
                assert result is not None and second is not None
                account = await auth.current_account(result[0])
                assert account is not None
                self.assertEqual(account.id, owner)
                self.assertTrue(await auth.logout(result[0]))
                self.assertFalse(await auth.logout(result[0]))
                self.assertIsNone(await auth.current_account(result[0]))
                self.assertIsNotNone(await auth.current_account(second[0]))

                current_token = second[0]
                third = await auth.login("owner", password)
                assert third is not None
                third_token = third[0]
                initial = await auth.active_sessions(current_token)
                assert initial is not None
                self.assertEqual(len(initial[1]), 2)
                self.assertTrue(await auth.revoke_other_sessions(current_token))
                self.assertIsNone(await auth.current_account(third_token))
                self.assertIsNotNone(await auth.current_account(current_token))

                other_device = await auth.login("owner", password)
                assert other_device is not None
                new_password = "disposable-ci-updated-password"
                self.assertEqual(
                    await auth.change_password(current_token, "wrong", new_password),
                    "wrong_password",
                )
                self.assertIsNotNone(await auth.current_account(other_device[0]))
                self.assertEqual(
                    await auth.change_password(current_token, password, new_password),
                    "changed",
                )
                self.assertIsNone(await auth.current_account(other_device[0]))
                self.assertIsNotNone(await auth.current_account(current_token))
                self.assertIsNone(await auth.login("owner", password))
                self.assertIsNotNone(await auth.login("owner", new_password))

                service = invitations_service(session)
                expired, _ = await service.issue(owner)
                now = datetime.now(UTC)
                async with session.begin():
                    invitation = await session.scalar(
                        select(Invitation).where(
                            Invitation.token_hash == hash_token(expired)
                        )
                    )
                    assert invitation is not None
                    invitation.created_at = now - timedelta(days=2)
                    invitation.expires_at = now - timedelta(days=1)
                with self.assertRaises(InvalidInvitationError):
                    await service.accept(expired, "candidate", password)

                token, _ = await service.issue(owner)
                other_token, _ = await service.issue(owner)
                with self.assertRaises(InvitationConflictError):
                    await service.accept(token, "owner", password)

            async def accept(login: str) -> str:
                async with factory() as session:
                    service = invitations_service(session)
                    try:
                        account = await service.accept(token, login, password)
                    except InvalidInvitationError:
                        return "invalid"
                    self.assertEqual(account.role, "member")
                    return "accepted"

            self.assertCountEqual(
                await asyncio.gather(accept("first"), accept("second")),
                ["accepted", "invalid"],
            )

            async with factory() as session:
                service = invitations_service(session)
                with self.assertRaises(InvitationConflictError):
                    await service.issue(owner)
                with self.assertRaises(InvitationConflictError):
                    await service.accept(other_token, "third", password)
                unused = await session.scalar(
                    select(Invitation).where(
                        Invitation.token_hash == hash_token(other_token)
                    )
                )
                assert unused is not None
                self.assertIsNone(unused.used_at)
