import os
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, skipUnless
from uuid import UUID, uuid4

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import open_db_engine
from app.infrastructure.photo_storage import InvalidPhotoError, PhotoStorage
from app.models.account import Account
from app.models.post import Post
from app.models.post_comment import PostComment
from app.models.post_favorite import PostFavorite
from app.repositories.favorites import FavoritesRepository
from app.repositories.posts import PostsRepository
from app.repositories.whats_new import WhatsNewRepository
from app.services.errors import PostForbiddenError, PostNotFoundError
from app.services.favorites import FavoritesService
from app.services.posts import PostsService
from tests.http_helpers import png


@skipUnless(
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("POSTGRES_DB") == "family_ci",
    "Requires the disposable PostgreSQL service in GitHub Actions",
)
class PostsIntegrationTest(IsolatedAsyncioTestCase):
    async def test_favorites_are_private_idempotent_and_hide_deleted_posts(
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
                    await self._exercise_favorites(session)
            finally:
                await outer.rollback()

    async def _exercise_favorites(self, session: AsyncSession) -> None:
        async with session.begin():
            for role in ("owner", "member"):
                await session.execute(
                    insert(Account)
                    .values(
                        login=f"favorites-ci-{role}", role=role, password_hash="unused"
                    )
                    .on_conflict_do_nothing()
                )
            owner = await session.scalar(
                select(Account.id).where(Account.role == "owner")
            )
            member = await session.scalar(
                select(Account.id).where(Account.role == "member")
            )
            assert owner is not None and member is not None
            first = Post(
                id=uuid4(), author_id=owner, text="first", created_at=datetime.now(UTC)
            )
            second = Post(
                id=uuid4(),
                author_id=member,
                text="second",
                created_at=datetime.now(UTC),
            )
            session.add_all([first, second])
        favorites = FavoritesService(FavoritesRepository(session), session.begin)
        await favorites.save(owner, first.id)
        await favorites.save(owner, first.id)
        await favorites.save(owner, second.id)
        await favorites.save(member, second.id)
        await favorites.remove(member, first.id)

        async with session.begin():
            # PostgreSQL now() is fixed across all savepoints of this fixture.
            earlier = await session.get(PostFavorite, (owner, first.id))
            assert earlier is not None
            earlier.saved_at -= timedelta(seconds=1)
            self.assertEqual(
                set(await favorites.state(owner, [first.id, second.id])),
                {first.id, second.id},
            )
            self.assertEqual(
                await favorites.state(member, [first.id, second.id]), [second.id]
            )
            self.assertEqual(
                [post.id for post in await favorites.list(owner, 1, 0)], [second.id]
            )
            self.assertEqual(
                [post.id for post in await favorites.list(owner, 1, 1)], [first.id]
            )
            second.deleted_at = datetime.now(UTC)

        async with session.begin():
            self.assertEqual(await favorites.list(member, 20, 0), [])
            self.assertEqual(
                await favorites.state(owner, [first.id, second.id]), [first.id]
            )
        with self.assertRaises(PostNotFoundError):
            await favorites.save(member, second.id)

        async with session.begin():
            second.deleted_at = None
        async with session.begin():
            self.assertEqual(
                [post.id for post in await favorites.list(member, 20, 0)], [second.id]
            )
            await session.delete(second)
        async with session.begin():
            count = await session.scalar(
                select(func.count())
                .select_from(PostFavorite)
                .where(PostFavorite.post_id == second.id)
            )
            self.assertEqual(count, 0)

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

    async def test_whats_new_is_private_and_only_advances_posts_seen(self) -> None:
        now = datetime.now(UTC)
        async with open_db_engine() as engine, engine.connect() as connection:
            outer = await connection.begin()
            try:
                async with AsyncSession(connection) as session:
                    for role in ("owner", "member"):
                        await session.execute(
                            insert(Account)
                            .values(
                                login=f"whats-new-{role}",
                                role=role,
                                password_hash="unused",
                                created_at=now - timedelta(days=3),
                            )
                            .on_conflict_do_nothing()
                        )
                    rows = await session.execute(select(Account.role, Account.id))
                    ids = {role: account_id for role, account_id in rows}
                    owner, member = ids["owner"], ids["member"]
                    # The invitation suite can create these accounts first.
                    await session.execute(
                        update(Account)
                        .where(Account.id.in_([owner, member]))
                        .values(created_at=now - timedelta(days=3), posts_seen_at=None)
                    )
                    own = Post(id=uuid4(), author_id=owner, text="mine", created_at=now)
                    foreign = Post(
                        id=uuid4(), author_id=member, text="new", created_at=now
                    )
                    older = Post(
                        id=uuid4(),
                        author_id=member,
                        text="before",
                        created_at=now - timedelta(days=1),
                    )
                    hidden = Post(
                        id=uuid4(),
                        author_id=member,
                        text="hidden",
                        created_at=now,
                        deleted_at=now,
                    )
                    session.add_all([own, foreign, older, hidden])
                    await session.flush()
                    unread = PostComment(
                        id=uuid4(),
                        post_id=own.id,
                        author_id=member,
                        text="unread",
                        created_at=now,
                    )
                    session.add_all(
                        [
                            unread,
                            PostComment(
                                id=uuid4(),
                                post_id=foreign.id,
                                author_id=owner,
                                text="own",
                                created_at=now,
                            ),
                            PostComment(
                                id=uuid4(),
                                post_id=own.id,
                                author_id=member,
                                text="read",
                                read_by_other=True,
                                created_at=now,
                            ),
                            PostComment(
                                id=uuid4(),
                                post_id=hidden.id,
                                author_id=member,
                                text="hidden",
                                created_at=now,
                            ),
                        ]
                    )
                    await session.flush()

                    repo = WhatsNewRepository(session)
                    self.assertEqual(
                        [post.id for post in await repo.posts(owner, 20)],
                        [foreign.id, older.id],
                    )
                    self.assertEqual(
                        [comment.id for comment in await repo.comments(owner, 20)],
                        [unread.id],
                    )
                    self.assertFalse(await repo.mark_posts_seen(owner, own.id))
                    self.assertFalse(await repo.mark_posts_seen(owner, hidden.id))
                    self.assertTrue(await repo.mark_posts_seen(owner, foreign.id))
                    self.assertTrue(await repo.mark_posts_seen(owner, older.id))
                    self.assertEqual(await repo.posts(owner, 20), [])
                    self.assertEqual(
                        [post.id for post in await repo.posts(member, 20)], [own.id]
                    )
                    self.assertEqual(
                        [comment.id for comment in await repo.comments(owner, 20)],
                        [unread.id],
                    )
            finally:
                await outer.rollback()

    async def test_memories_use_event_date_or_utc_publication_and_exclude_deleted(
        self,
    ) -> None:
        async with open_db_engine() as engine, engine.connect() as connection:
            outer = await connection.begin()
            try:
                async with AsyncSession(connection) as session:
                    await session.execute(
                        text("SET LOCAL TIME ZONE 'America/New_York'")
                    )
                    await session.execute(
                        insert(Account)
                        .values(
                            login="memories-ci-owner",
                            role="owner",
                            password_hash="unused",
                        )
                        .on_conflict_do_nothing()
                    )
                    owner = await session.scalar(
                        select(Account.id).where(Account.role == "owner")
                    )
                    assert owner is not None
                    event, fallback, replaced, deleted, same_year, future = [
                        Post(id=uuid4(), author_id=owner, text="memory")
                        for _ in range(6)
                    ]
                    event.event_date = date(2024, 2, 29)
                    event.created_at = datetime(2026, 8, 24, tzinfo=UTC)
                    fallback.created_at = datetime(2020, 2, 29, 1, tzinfo=UTC)
                    replaced.created_at = fallback.created_at
                    replaced.event_date = date(2020, 2, 28)
                    deleted.created_at = fallback.created_at
                    deleted.deleted_at = datetime(2026, 8, 25, tzinfo=UTC)
                    same_year.created_at = datetime(2028, 2, 29, tzinfo=UTC)
                    future.created_at = datetime(2032, 2, 29, tzinfo=UTC)
                    session.add_all(
                        [event, fallback, replaced, deleted, same_year, future]
                    )
                    await session.flush()

                    repo = PostsRepository(session)
                    day = date(2028, 2, 29)
                    self.assertEqual(
                        [post.id for post in await repo.list_memories(day, 1, 0)],
                        [event.id],
                    )
                    self.assertEqual(
                        [post.id for post in await repo.list_memories(day, 20, 1)],
                        [fallback.id],
                    )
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
