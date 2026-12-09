import os
from datetime import UTC, datetime, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, skipUnless
from uuid import UUID, uuid4

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import open_db_engine
from app.infrastructure.photo_storage import InvalidPhotoError, PhotoStorage
from app.models.account import Account
from app.models.post import Post
from app.repositories.posts import PostsRepository
from app.services.errors import PostForbiddenError, PostNotFoundError
from app.services.posts import PostsService
from tests.http_helpers import png


@skipUnless(
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("POSTGRES_DB") == "family_ci",
    "Requires the disposable PostgreSQL service in GitHub Actions",
)
class PostsIntegrationTest(IsolatedAsyncioTestCase):
    async def test_persistent_feed_reorder_rollback_and_soft_delete(self) -> None:
        with TemporaryDirectory() as folder:
            storage = PhotoStorage(Path(folder))
            async with open_db_engine() as engine, engine.connect() as connection:
                outer = await connection.begin()
                try:
                    async with AsyncSession(
                        connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        await self._exercise(session, storage)
                finally:
                    await outer.rollback()

    async def _exercise(self, session: AsyncSession, storage: PhotoStorage) -> None:
        async with session.begin():
            await session.execute(
                insert(Account)
                .values(login="posts-ci-owner", role="owner", password_hash="unused")
                .on_conflict_do_nothing()
            )
            author_id = await session.scalar(
                select(Account.id).where(Account.role == "owner")
            )
            await session.execute(
                insert(Account)
                .values(login="posts-ci-member", role="member", password_hash="unused")
                .on_conflict_do_nothing()
            )
            member_id = await session.scalar(
                select(Account.id).where(Account.role == "member")
            )
        assert author_id is not None and member_id is not None
        repo = PostsRepository(session)
        service = PostsService(repo, storage, session.begin)

        with BytesIO(png("red")) as red, BytesIO(png("blue")) as blue:
            post = await service.create(author_id, "caption", [red, blue])
        post_id = post.id
        first, second = [photo.id for photo in post.photos]
        other = await service.create(author_id, "second", [])
        other_id = other.id
        for _ in range(2):
            await service.set_heart(post_id, member_id, enabled=True)
        session.expunge_all()
        async with session.begin():
            self.assertEqual((await service.get(post_id)).hearted_by, member_id)
        for _ in range(2):
            await service.set_heart(post_id, member_id, enabled=False)
        session.expunge_all()
        async with session.begin():
            post = await service.get(post_id)
            other = await service.get(other_id)
            self.assertIsNone(post.hearted_by)
        tied_at = datetime.now(UTC)
        async with session.begin():
            post.created_at = other.created_at = tied_at
        self.assertEqual(
            await self._feed_ids(session, service),
            sorted([post.id, other.id], reverse=True),
        )
        session.expunge_all()

        with self.assertRaises(PostForbiddenError):
            await service.delete(post_id, uuid4())
        await service.edit(post_id, author_id, None, [second, first], [])
        async with session.begin():
            # The savepoint fixture doesn't commit the outer transaction.
            await session.execute(
                text("SET CONSTRAINTS uq_post_photos_position IMMEDIATE")
            )
            await session.execute(
                text("SET CONSTRAINTS uq_post_photos_position DEFERRED")
            )
        session.expunge_all()
        with BytesIO(png()) as valid, BytesIO(b"bad") as invalid:
            with self.assertRaises(InvalidPhotoError):
                await service.edit(
                    post_id, author_id, "failed", [0, 1], [valid, invalid]
                )

        async with session.begin():
            loaded = await service.get(post_id)
            self.assertEqual([photo.id for photo in loaded.photos], [second, first])
            self.assertEqual(loaded.text, "caption")
            old_path, _ = await service.photo(post_id, first)
            self.assertTrue(old_path.is_file())
        self.assertEqual(len(list(storage.root.iterdir())), 2)
        with BytesIO(png()) as image, self.assertRaises(IntegrityError):
            await service.create(uuid4(), "invalid author", [image])
        self.assertEqual(len(list(storage.root.iterdir())), 2)

        await service.edit(post_id, author_id, None, [second], [])
        self.assertFalse(old_path.exists())
        async with session.begin():
            with self.assertRaises(PostNotFoundError):
                await service.photo(post_id, first)

        await service.delete(post_id, author_id)
        self.assertEqual(await self._feed_ids(session, service), [other.id])
        async with session.begin():
            with self.assertRaises(PostNotFoundError):
                await service.photo(post_id, second)
            deleted = await session.get(Post, post_id)
            assert deleted is not None and deleted.deleted_at is not None
            self.assertGreater(deleted.deleted_at, tied_at - timedelta(seconds=1))
        self.assertEqual(len(list(storage.root.iterdir())), 1)

    async def _feed_ids(
        self, session: AsyncSession, service: PostsService
    ) -> list[UUID]:
        async with session.begin():
            return [post.id for post in await service.list(20, 0)]
