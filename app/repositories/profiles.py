from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.account import Account
from app.models.profile_avatar import ProfileAvatar


class ProfilesRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self) -> list[tuple[UUID, str, UUID | None]]:
        rows = await self.session.execute(
            select(
                Account.id,
                func.coalesce(Account.display_name, Account.login),
                ProfileAvatar.revision,
            )
            .outerjoin(ProfileAvatar, Account.id == ProfileAvatar.account_id)
            .order_by(Account.id)
        )
        return [(account_id, name, revision) for account_id, name, revision in rows]

    async def set_name(self, account_id: UUID, name: str | None) -> None:
        await self.session.execute(
            update(Account).where(Account.id == account_id).values(display_name=name)
        )

    async def set_avatar(self, account_id: UUID, content: bytes) -> None:
        statement = insert(ProfileAvatar).values(
            account_id=account_id, revision=uuid4(), content=content
        )
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[ProfileAvatar.account_id],
                set_={
                    "revision": statement.excluded.revision,
                    "content": statement.excluded.content,
                },
            )
        )

    async def remove_avatar(self, account_id: UUID) -> None:
        await self.session.execute(
            delete(ProfileAvatar).where(ProfileAvatar.account_id == account_id)
        )

    async def avatar(self, account_id: UUID, revision: UUID) -> bytes | None:
        return await self.session.scalar(
            select(ProfileAvatar.content).where(
                ProfileAvatar.account_id == account_id,
                ProfileAvatar.revision == revision,
            )
        )
