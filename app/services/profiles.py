import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from uuid import UUID

from app.infrastructure.photo_preview import render_avatar
from app.repositories.profiles import ProfilesRepository


class ProfilesService:
    def __init__(
        self,
        profiles: ProfilesRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self.profiles = profiles
        self.begin = begin

    async def list(self) -> list[tuple[UUID, str, UUID | None]]:
        return await self.profiles.list()

    async def rename(self, account_id: UUID, name: str | None) -> None:
        async with self.begin():
            await self.profiles.set_name(account_id, name)

    async def upload_avatar(self, account_id: UUID, image: bytes) -> None:
        content = await asyncio.to_thread(render_avatar, image)
        async with self.begin():
            await self.profiles.set_avatar(account_id, content)

    async def clear_avatar(self, account_id: UUID) -> None:
        async with self.begin():
            await self.profiles.remove_avatar(account_id)

    async def avatar(self, account_id: UUID, revision: UUID) -> bytes | None:
        return await self.profiles.avatar(account_id, revision)
