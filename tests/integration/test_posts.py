import asyncio
import os
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, skipUnless
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import open_db_engine
from app.core.maintenance import purge_detached_media
from app.infrastructure.media_storage import MediaStorage
from app.models.account import Account
from app.models.post import Post
from app.models.post_comment import PostComment
from app.models.post_favorite import PostFavorite
from app.repositories.accounts import AccountsRepository
from app.repositories.albums import AlbumsRepository
from app.repositories.comments import CommentsRepository
from app.repositories.likes import LikesRepository
from app.repositories.photos import PhotosRepository
from app.repositories.posts import PostsRepository
from app.repositories.videos import VideosRepository
from app.services.accounts import AccountsService
from app.services.albums import AlbumsService
from app.services.comments import CommentsService
from app.services.errors import PostForbiddenError, PostNotFoundError
from app.services.likes import LikesService
from app.services.photos import PhotosService, PhotoUploadNotFoundError
from app.services.posts import PostsService
from app.services.videos import VideosService
from tests.http_helpers import png


@skipUnless(
    os.environ.get("GITHUB_ACTIONS") == "true"
    and os.environ.get("POSTGRES_DB") == "family_ci",
    "Requires the disposable PostgreSQL service in GitHub Actions",
)
class PostsIntegrationTest(IsolatedAsyncioTestCase):
    async def test_comments_read_does_not_wait_for_post_deletion(self) -> None:
        post_id = uuid4()
        comment_id = uuid4()
        async with open_db_engine() as engine:
            async with AsyncSession(engine) as setup, setup.begin():
                added_owner = await setup.scalar(
                    insert(Account)
                    .values(
                        login=f"comment-read-ci-{post_id}",
                        role="owner",
                        password_hash="unused",
                    )
                    .on_conflict_do_nothing()
                    .returning(Account.id)
                )
                author_id = added_owner or await setup.scalar(
                    select(Account.id).where(Account.role == "owner")
                )
                assert author_id is not None
                now = datetime.now(UTC)
                setup.add(
                    Post(id=post_id, author_id=author_id, text="post", created_at=now)
                )
                await setup.flush()
                setup.add(
                    PostComment(
                        id=comment_id,
                        post_id=post_id,
                        author_id=author_id,
                        text="comment",
                        created_at=now,
                    )
                )

            try:
                async with (
                    AsyncSession(engine) as writer,
                    AsyncSession(engine, expire_on_commit=False) as reader,
                ):
                    comments = CommentsService(CommentsRepository(reader), reader.begin)
                    async with writer.begin():
                        await writer.execute(
                            update(Post)
                            .where(Post.id == post_id)
                            .values(deleted_at=datetime.now(UTC))
                        )
                        # The read sees the last committed version while the
                        # write holds its lock, rather than waiting on that lock.
                        async with asyncio.timeout(5):
                            rows, next_offset = await comments.list(post_id, 20, 0)
                        self.assertEqual([row.id for row in rows], [comment_id])
                        self.assertIsNone(next_offset)
                    with self.assertRaises(PostNotFoundError):
                        await comments.list(post_id, 20, 0)
            finally:
                async with AsyncSession(engine) as cleanup, cleanup.begin():
                    await cleanup.execute(delete(Post).where(Post.id == post_id))
                    if added_owner is not None:
                        await cleanup.execute(
                            delete(Account).where(Account.id == added_owner)
                        )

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
            unread_from_member = uuid4()
            session.add_all([first, second])
            await session.flush()
            session.add(
                PostComment(
                    id=unread_from_member,
                    post_id=second.id,
                    author_id=member,
                    text="Comment by member",
                    created_at=datetime.now(UTC),
                )
            )
        accounts = AccountsService(AccountsRepository(session), session.begin)
        await accounts.set_favorite(owner, first.id, saved=True)
        await accounts.set_favorite(owner, first.id, saved=True)
        await accounts.set_favorite(owner, second.id, saved=True)
        await accounts.set_favorite(member, second.id, saved=True)
        await accounts.set_favorite(member, first.id, saved=False)

        async with session.begin():
            # PostgreSQL now() is fixed across all savepoints of this fixture.
            earlier = await session.get(PostFavorite, (owner, first.id))
            assert earlier is not None
            earlier.saved_at -= timedelta(seconds=1)
            owner_page = await accounts.favorites_page(owner, limit=1, offset=0)
            self.assertEqual([post.id for post in owner_page.items], [second.id])
            next_page = await accounts.favorites_page(owner, limit=1, offset=1)
            self.assertEqual([post.id for post in next_page.items], [first.id])
            self.assertEqual(owner_page.items[0].unread_comment_id, unread_from_member)
            self.assertEqual(owner_page.next_offset, 1)
            member_page = await accounts.favorites_page(member, limit=1, offset=0)
            self.assertIsNone(member_page.items[0].unread_comment_id)
            second.deleted_at = datetime.now(UTC)

        async with session.begin():
            self.assertEqual(
                (await accounts.favorites_page(member, limit=20, offset=0)).items, []
            )
            owner_page = await accounts.favorites_page(owner, limit=20, offset=0)
            self.assertEqual([post.id for post in owner_page.items], [first.id])
        with self.assertRaises(PostNotFoundError):
            await accounts.set_favorite(member, second.id, saved=True)

        async with session.begin():
            second.deleted_at = None
        async with session.begin():
            member_page = await accounts.favorites_page(member, limit=20, offset=0)
            self.assertEqual([post.id for post in member_page.items], [second.id])
            await session.delete(second)
        async with session.begin():
            count = await session.scalar(
                select(func.count())
                .select_from(PostFavorite)
                .where(PostFavorite.post_id == second.id)
            )
            self.assertEqual(count, 0)

    async def test_persistent_feed_reorder_rollback_and_delete(self) -> None:
        with TemporaryDirectory() as folder:
            storage = MediaStorage(Path(folder))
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

    async def test_mark_posts_seen_is_private_and_monotonic(self) -> None:
        now = datetime.now(UTC)
        async with open_db_engine() as engine, engine.connect() as connection:
            outer = await connection.begin()
            try:
                async with AsyncSession(connection) as session:
                    for role in ("owner", "member"):
                        await session.execute(
                            insert(Account)
                            .values(
                                login=f"posts-seen-{role}",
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

                    repo = AccountsRepository(session)
                    self.assertFalse(await repo.mark_posts_seen(owner, own.id))
                    self.assertFalse(await repo.mark_posts_seen(owner, hidden.id))
                    self.assertTrue(await repo.mark_posts_seen(owner, foreign.id))
                    self.assertTrue(await repo.mark_posts_seen(owner, older.id))
                    seen = dict(
                        (
                            await session.execute(
                                select(Account.id, Account.posts_seen_at)
                            )
                        )
                        .tuples()
                        .all()
                    )
                    self.assertEqual(seen[owner], now)
                    self.assertIsNone(seen[member])
                    self.assertFalse(unread.read_by_other)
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

    async def _exercise(self, session: AsyncSession, storage: MediaStorage) -> None:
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
        photos = PhotosService(PhotosRepository(session), storage, session.begin)
        service = PostsService(
            repo,
            session.begin,
            photos,
            VideosService(VideosRepository(session), storage, session.begin),
            AlbumsService(AlbumsRepository(session), session.begin, repo),
            CommentsRepository(session),
        )

        with BytesIO(png("red")) as red, BytesIO(png("blue")) as blue:
            ids = [(await photos.upload(author_id, image)).id for image in (red, blue)]
        post = await service.create(author_id, "caption", ids)
        post_id = post.id
        first, second = [attachment.id for attachment in post.attachments]
        other = await service.create(author_id, "second", [])
        other_id = other.id
        likes = LikesService(LikesRepository(session), session.begin)
        await likes.change(post_id, member_id, "like")
        await likes.change(post_id, member_id, "like")
        await likes.change(post_id, member_id, "wow")
        session.expunge_all()
        async with session.begin():
            post_row = await repo.get_visible(post_id)
            assert post_row is not None
            loaded = post_row.likes
            self.assertEqual(
                [(item.account_id, item.type) for item in loaded], [(member_id, "wow")]
            )
        for _ in range(2):
            await likes.change(post_id, member_id, None)
        session.expunge_all()
        async with session.begin():
            post = await repo.get_visible(post_id)
            other = await repo.get_visible(other_id)
            assert post is not None and other is not None
            self.assertEqual(post.likes, [])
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
        edited = await service.edit(post_id, author_id, None, [second, first])
        self.assertEqual(
            [attachment.id for attachment in edited.attachments], [second, first]
        )
        async with session.begin():
            # The savepoint fixture doesn't commit the outer transaction.
            await session.execute(
                text("SET CONSTRAINTS uq_post_photos_position IMMEDIATE")
            )
            await session.execute(
                text("SET CONSTRAINTS uq_post_photos_position DEFERRED")
            )
        session.expunge_all()
        with self.assertRaises(PhotoUploadNotFoundError):
            await service.edit(post_id, author_id, "failed", [uuid4()])

        async with session.begin():
            loaded = await service.get(post_id, author_id)
            self.assertEqual(
                [attachment.id for attachment in loaded.attachments], [second, first]
            )
            self.assertEqual(loaded.text, "caption")
            old_path, _ = await photos.original(author_id, first)
            self.assertTrue(old_path.is_file())
        self.assertEqual(len(list(storage.root.iterdir())), 2)
        with BytesIO(png()) as image, self.assertRaises(IntegrityError):
            await photos.upload(uuid4(), image)
        self.assertEqual(len(list(storage.root.iterdir())), 2)

        await service.edit(post_id, author_id, None, [second])
        self.assertFalse(old_path.exists())
        async with session.begin():
            with self.assertRaises(PhotoUploadNotFoundError):
                await photos.original(author_id, first)
            cleanup = await repo.lock_media_cleanup(50)
            self.assertEqual(len(cleanup), 1)
            self.assertFalse(cleanup[0].is_video)
            self.assertEqual(cleanup[0].size_bytes, len(png()))
        await purge_detached_media(session, repo, storage)
        async with session.begin():
            self.assertEqual(await repo.lock_media_cleanup(50), [])

        await service.delete(post_id, author_id)
        self.assertEqual(await self._feed_ids(session, service), [other.id])
        async with session.begin():
            with self.assertRaises(PhotoUploadNotFoundError):
                await photos.original(author_id, second)
            self.assertIsNone(await session.get(Post, post_id))
        self.assertEqual(list(storage.root.iterdir()), [])

    async def _feed_ids(
        self, session: AsyncSession, service: PostsService
    ) -> list[UUID]:
        async with session.begin():
            return [post.id for post in await service.posts.list_visible(20, 0)]
