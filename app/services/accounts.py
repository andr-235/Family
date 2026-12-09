import asyncio
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from uuid import UUID

from app.core.utils.credentials import normalize_login
from app.core.utils.pagination import slice_offset_page
from app.core.utils.passwords import hash_password
from app.infrastructure.photos.preview import render_avatar
from app.repositories.accounts import AccountsRepository, ProfileView
from app.services.errors import PostNotFoundError
from app.services.post_views import PostsPage


@dataclass(frozen=True)
class StorageUsage:
    photos_bytes: int
    videos_bytes: int
    pending_cleanup_bytes: int

    @property
    def total_bytes(self) -> int:
        return self.photos_bytes + self.videos_bytes


class AccountsService:
    def __init__(
        self,
        accounts: AccountsRepository,
        begin: Callable[[], AbstractAsyncContextManager[object]],
    ) -> None:
        self._accounts = accounts
        self._begin = begin

    async def create_owner(self, login: str, password: str) -> UUID | None:
        login = normalize_login(login)
        if not login or not password.strip():
            raise ValueError("Логин и пароль не должны быть пустыми.")
        password_hash = await hash_password(password)
        async with self._begin():
            account = await self._accounts.create(login, password_hash, role="owner")
        return account.id if account is not None else None

    async def favorites_page(
        self, account_id: UUID, *, limit: int, offset: int
    ) -> PostsPage:
        rows = await self._accounts.list_favorites(account_id, limit + 1, offset)
        page, next_offset = slice_offset_page(rows, limit, offset)
        return PostsPage.from_posts(
            [post for post, _ in page],
            limit=limit,
            offset=offset,
            next_offset=next_offset,
            unread={post.id: unread for post, unread in page if unread is not None},
            favorite_ids={post.id for post, _ in page},
        )

    async def set_favorite(
        self, account_id: UUID, post_id: UUID, *, saved: bool
    ) -> None:
        async with self._begin():
            if saved:
                if not await self._accounts.lock_post_for_favorite(post_id):
                    raise PostNotFoundError
                await self._accounts.add_favorite(account_id, post_id)
            else:
                await self._accounts.remove_favorite(account_id, post_id)

    async def list_profiles(self) -> list[ProfileView]:
        return await self._accounts.list_profiles()

    async def rename_profile(self, account_id: UUID, name: str | None) -> None:
        async with self._begin():
            await self._accounts.set_name(account_id, name)

    async def upload_avatar(self, account_id: UUID, image: bytes) -> None:
        content = await asyncio.to_thread(render_avatar, image)
        async with self._begin():
            await self._accounts.set_avatar(account_id, content)

    async def clear_avatar(self, account_id: UUID) -> None:
        async with self._begin():
            await self._accounts.remove_avatar(account_id)

    async def get_avatar(self, account_id: UUID, revision: UUID) -> bytes | None:
        return await self._accounts.get_avatar(account_id, revision)

    async def storage_usage(self) -> StorageUsage:
        return StorageUsage(*await self._accounts.original_bytes())

    async def mark_posts_seen(self, account_id: UUID, through_post_id: UUID) -> None:
        async with self._begin():
            if not await self._accounts.mark_posts_seen(account_id, through_post_id):
                raise PostNotFoundError
