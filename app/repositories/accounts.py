from typing import Literal, NamedTuple
from uuid import UUID, uuid4

from sqlalchemy import delete, false, func, select, true, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.account import Account
from app.models.chat import ChatAttachment
from app.models.media_cleanup import PendingMediaDeletion
from app.models.post import Post
from app.models.post_favorite import PostFavorite
from app.models.post_photo import PostPhoto
from app.models.profile_avatar import ProfileAvatar
from app.repositories.comments import latest_unread_comment_id


class ProfileView(NamedTuple):
    id: UUID
    display_name: str
    avatar_revision: UUID | None


class AccountsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_login(self, login: str, *, lock: bool = False) -> Account | None:
        stmt = select(Account).where(Account.login == login)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        result = await self._session.scalars(stmt)
        return result.one_or_none()

    async def get_for_update(self, account_id: UUID) -> Account | None:
        return await self._session.get(
            Account, account_id, with_for_update=True, populate_existing=True
        )

    async def has_member(self) -> bool:
        stmt = select(Account.id).where(Account.role == "member")
        return await self._session.scalar(stmt) is not None

    async def create(
        self, login: str, password_hash: str, *, role: Literal["owner", "member"]
    ) -> Account | None:
        stmt = (
            insert(Account)
            .values(login=login, password_hash=password_hash, role=role)
            .on_conflict_do_nothing()
            .returning(Account)
        )
        return await self._session.scalar(stmt)

    async def list_favorites(
        self, account_id: UUID, limit: int, offset: int
    ) -> list[tuple[Post, UUID | None]]:
        rows = await self._session.execute(
            select(Post, latest_unread_comment_id(account_id))
            .join(PostFavorite, PostFavorite.post_id == Post.id)
            .where(PostFavorite.account_id == account_id, Post.deleted_at.is_(None))
            .options(selectinload(Post.photos))
            .order_by(PostFavorite.saved_at.desc(), PostFavorite.post_id.desc())
            .limit(limit)
            .offset(offset)
        )
        return [(post, unread_id) for post, unread_id in rows]

    async def lock_post_for_favorite(self, post_id: UUID) -> bool:
        post = await self._session.scalar(
            select(Post.id)
            .where(Post.id == post_id, Post.deleted_at.is_(None))
            .with_for_update()
        )
        return post is not None

    async def add_favorite(self, account_id: UUID, post_id: UUID) -> None:
        await self._session.execute(
            insert(PostFavorite)
            .values(account_id=account_id, post_id=post_id)
            .on_conflict_do_nothing(index_elements=["account_id", "post_id"])
        )

    async def remove_favorite(self, account_id: UUID, post_id: UUID) -> None:
        await self._session.execute(
            delete(PostFavorite).where(
                PostFavorite.account_id == account_id, PostFavorite.post_id == post_id
            )
        )

    async def list_profiles(self) -> list[ProfileView]:
        rows = await self._session.execute(
            select(
                Account.id,
                func.coalesce(Account.display_name, Account.login),
                ProfileAvatar.revision,
            )
            .outerjoin(ProfileAvatar, Account.id == ProfileAvatar.account_id)
            .order_by(Account.id)
        )
        return [
            ProfileView(account_id, name, revision)
            for account_id, name, revision in rows
        ]

    async def set_name(self, account_id: UUID, name: str | None) -> None:
        await self._session.execute(
            update(Account).where(Account.id == account_id).values(display_name=name)
        )

    async def set_avatar(self, account_id: UUID, content: bytes) -> None:
        statement = insert(ProfileAvatar).values(
            account_id=account_id, revision=uuid4(), content=content
        )
        await self._session.execute(
            statement.on_conflict_do_update(
                index_elements=[ProfileAvatar.account_id],
                set_={
                    "revision": statement.excluded.revision,
                    "content": statement.excluded.content,
                },
            )
        )

    async def remove_avatar(self, account_id: UUID) -> None:
        await self._session.execute(
            delete(ProfileAvatar).where(ProfileAvatar.account_id == account_id)
        )

    async def get_avatar(self, account_id: UUID, revision: UUID) -> bytes | None:
        return await self._session.scalar(
            select(ProfileAvatar.content).where(
                ProfileAvatar.account_id == account_id,
                ProfileAvatar.revision == revision,
            )
        )

    async def original_bytes(self) -> tuple[int, int, int]:
        media = (
            select(
                PostPhoto.size_bytes.label("size_bytes"),
                Post.deleted_at.is_not(None).label("pending"),
                false().label("video"),
            )
            .join(Post, Post.id == PostPhoto.post_id)
            .union_all(
                select(
                    Post.video_size_bytes, Post.deleted_at.is_not(None), true()
                ).where(Post.video_key.is_not(None)),
                select(
                    ChatAttachment.size_bytes, false(), ChatAttachment.type == "video"
                ),
                select(
                    PendingMediaDeletion.size_bytes,
                    true(),
                    PendingMediaDeletion.is_video,
                ),
            )
            .subquery()
        )
        size = func.sum(media.c.size_bytes)
        result = await self._session.execute(
            select(
                func.coalesce(size.filter(media.c.video.is_(False)), 0),
                func.coalesce(size.filter(media.c.video.is_(True)), 0),
                func.coalesce(size.filter(media.c.pending.is_(True)), 0),
            )
        )
        photos, videos, pending = result.one()
        return photos, videos, pending

    async def mark_posts_seen(self, account_id: UUID, through_post_id: UUID) -> bool:
        seen_at = await self._session.scalar(
            select(Post.created_at).where(
                Post.id == through_post_id,
                Post.author_id != account_id,
                Post.deleted_at.is_(None),
            )
        )
        if seen_at is None:
            return False
        await self._session.execute(
            update(Account)
            .where(
                Account.id == account_id,
                func.coalesce(Account.posts_seen_at, Account.created_at) < seen_at,
            )
            .values(posts_seen_at=seen_at)
        )
        return True
