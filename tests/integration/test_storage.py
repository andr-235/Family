import os
from datetime import UTC, datetime, timedelta
from unittest import IsolatedAsyncioTestCase, skipUnless
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import open_db_engine
from app.models.account import Account
from app.models.media_cleanup import PendingMediaDeletion
from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.repositories.accounts import AccountsRepository
from app.services.accounts import AccountsService


@skipUnless(
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("POSTGRES_DB") == "family_ci",
    "Requires the disposable PostgreSQL service in GitHub Actions",
)
class StorageIntegrationTest(IsolatedAsyncioTestCase):
    async def test_usage_counts_each_original_once_and_tracks_deleted_posts(
        self,
    ) -> None:
        async with open_db_engine() as engine, engine.connect() as connection:
            outer = await connection.begin()
            try:
                async with AsyncSession(
                    connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                ) as session:
                    await self._exercise_usage(session)
            finally:
                await outer.rollback()

    async def _exercise_usage(self, session: AsyncSession) -> None:
        service = AccountsService(AccountsRepository(session), session.begin)
        now = datetime.now(UTC)
        detached_photo = uuid4()
        detached_video = uuid4()
        async with session.begin():
            before = await service.storage_usage()
            await session.execute(
                insert(Account)
                .values(login="storage-ci", role="owner", password_hash="unused")
                .on_conflict_do_nothing()
            )
            author = await session.scalar(
                select(Account.id).where(Account.role == "owner")
            )
            assert author is not None
            active = Post(
                id=uuid4(),
                author_id=author,
                created_at=now,
                video_key=uuid4(),
                video_content_type="video/mp4",
                video_size_bytes=1000,
                video_duration_ms=1000,
                photos=[_photo(1, 200), _photo(2, 300)],
            )
            deleted = Post(
                id=uuid4(),
                author_id=author,
                created_at=now - timedelta(days=8),
                deleted_at=now - timedelta(days=8),
                video_key=uuid4(),
                video_content_type="video/webm",
                video_size_bytes=50,
                video_duration_ms=1000,
                photos=[_photo(1, 60)],
            )
            session.add_all(
                (
                    active,
                    deleted,
                    PendingMediaDeletion(
                        storage_key=detached_photo,
                        size_bytes=17,
                        attempted_at=now,
                        is_video=False,
                    ),
                    PendingMediaDeletion(
                        storage_key=detached_video,
                        size_bytes=23,
                        attempted_at=now,
                        is_video=True,
                    ),
                )
            )

        async with session.begin():
            usage = await service.storage_usage()
            self.assertEqual(usage.photos_bytes - before.photos_bytes, 577)
            self.assertEqual(usage.videos_bytes - before.videos_bytes, 1073)
            self.assertEqual(usage.total_bytes - before.total_bytes, 1650)
            self.assertEqual(
                usage.pending_cleanup_bytes - before.pending_cleanup_bytes, 150
            )
            await session.delete(deleted)
            for key in (detached_photo, detached_video):
                queued = await session.get(PendingMediaDeletion, key)
                assert queued is not None
                await session.delete(queued)

        async with session.begin():
            usage = await service.storage_usage()
            self.assertEqual(usage.total_bytes - before.total_bytes, 1500)
            self.assertEqual(usage.pending_cleanup_bytes, before.pending_cleanup_bytes)


def _photo(position: int, size: int) -> PostPhoto:
    return PostPhoto(
        id=uuid4(),
        storage_key=uuid4(),
        position=position,
        content_type="image/jpeg",
        size_bytes=size,
    )
