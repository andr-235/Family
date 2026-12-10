import re
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta, timezone
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import Mock
from uuid import uuid4

from app.models.post import Post
from app.repositories.comments import CommentsRepository
from app.repositories.posts import PostsRepository
from app.services.albums import AlbumsService
from app.services.errors import InvalidPostError
from app.services.feed_cursor import FeedCursor
from app.services.photos import PhotosService
from app.services.posts import PostsService, _post_text, _search_excerpt
from app.services.videos import VideosService


@asynccontextmanager
async def transaction():
    yield


class SearchExcerptTest(TestCase):
    TEXT = "".join(f"{index % 10}" for index in range(400))

    def test_text_within_the_limit_is_returned_unchanged(self) -> None:
        text = "a" * 140 + "term" + "b" * 6
        self.assertEqual(len(text), 150)
        self.assertEqual(_search_excerpt(text, re.compile("term")), text)

    def test_match_at_the_start_keeps_the_excerpt_head(self) -> None:
        text = "term" + self.TEXT
        self.assertEqual(
            _search_excerpt(text, re.compile("term")),
            text[:149] + "…",
        )

    def test_without_a_pattern_the_excerpt_starts_at_zero(self) -> None:
        self.assertEqual(_search_excerpt(self.TEXT, None), self.TEXT[:149] + "…")

    def test_match_is_centred_and_ellipsised_on_both_sides(self) -> None:
        text = self.TEXT[:40] + "term" + self.TEXT[44:]
        self.assertEqual(
            _search_excerpt(text, re.compile("term")),
            "…" + text[12:160] + "…",
        )

    def test_start_is_clamped_so_the_excerpt_keeps_the_limit(self) -> None:
        text = self.TEXT[:350] + "term" + self.TEXT[354:]
        excerpt = _search_excerpt(text, re.compile("term"))
        self.assertEqual(excerpt, "…" + text[251:])
        self.assertEqual(len(excerpt), 150)


class PostsServiceTest(IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.posts = Mock(spec_set=PostsRepository)
        self.photos = Mock(spec_set=PhotosService)
        self.videos = Mock(spec_set=VideosService)
        self.albums = Mock(spec_set=AlbumsService)
        self.comments = Mock(spec_set=CommentsRepository)
        self.service = PostsService(
            self.posts,
            transaction,
            self.photos,
            self.videos,
            self.albums,
            self.comments,
        )
        self.author = uuid4()
        self.reader = uuid4()
        self.posts.unread_comments.return_value = {}
        self.posts.favorite_ids.return_value = set()
        self.albums.get_assignment.return_value = None
        self.comments.list_ids.return_value = []

    def make_post(self, **overrides) -> Post:
        values = {
            "id": uuid4(),
            "author_id": self.author,
            "text": None,
            "event_date": None,
            "created_at": datetime.now(UTC),
            "updated_at": None,
            "photos": [],
            "likes": [],
            "video_key": None,
            "video_content_type": None,
            "video_size_bytes": None,
            "video_duration_ms": None,
        }
        values.update(overrides)
        return Post(**values)

    async def test_details_use_the_reader_for_unread_album_and_favorites(self) -> None:
        post = self.make_post()
        unread_id, album_id = uuid4(), uuid4()
        self.posts.get_visible.return_value = post
        self.posts.unread_comments.side_effect = lambda ids, reader: (
            {post.id: unread_id} if reader == self.reader else {}
        )
        self.albums.get_assignment.side_effect = lambda value: (
            album_id if value == post.id else None
        )
        self.comments.list_ids.return_value = [unread_id]
        self.posts.favorite_ids.side_effect = lambda ids, reader: (
            {post.id} if reader == self.reader else set()
        )

        view = await self.service.get(post.id, self.reader)

        self.assertEqual(
            (view.unread_comment_id, view.album_id, view.is_favorite),
            (unread_id, album_id, True),
        )
        self.assertEqual(view.comment_ids, [unread_id])

    async def test_create_uses_the_author_and_the_validated_text(self) -> None:
        self.photos.replace_attachments.return_value = ([], [])

        view = await self.service.create(self.author, "  hello  ", [])

        self.assertEqual((view.text, view.like), ("  hello  ", None))
        created = self.posts.add.call_args.args[0]
        self.assertEqual((created.author_id, created.text), (self.author, "  hello  "))

    async def test_edit_defaults_keep_event_date_and_album(self) -> None:
        post = self.make_post(text="old", event_date=date(2026, 1, 1), updated_at=None)
        self.posts.get_for_update.return_value = post

        await self.service.edit(post.id, self.author, "new", None)

        self.assertEqual(post.event_date, date(2026, 1, 1))
        self.albums.assign_locked_post.assert_not_awaited()
        self.assertIsNotNone(post.updated_at)

    async def test_edit_without_changes_still_touches_the_timestamp(self) -> None:
        post = self.make_post(text="old", updated_at=None)
        self.posts.get_for_update.return_value = post

        await self.service.edit(post.id, self.author, None, None)

        self.assertIsNotNone(post.updated_at)

    async def test_replacing_photos_touches_the_timestamp(self) -> None:
        key = uuid4()
        post = self.make_post(
            video_key=key,
            video_content_type="video/mp4",
            video_size_bytes=10,
            video_duration_ms=1,
            updated_at=None,
        )
        self.posts.get_for_update.return_value = post
        self.photos.replace_attachments.return_value = ([], [])

        await self.service.edit(
            post.id, self.author, None, [], update_album=True, video_id=key
        )

        self.assertIsNotNone(post.updated_at)

    async def test_edit_keeps_a_post_with_only_a_video(self) -> None:
        post = self.make_post(
            video_key=uuid4(),
            video_content_type="video/mp4",
            video_size_bytes=10,
            video_duration_ms=1,
        )
        self.posts.get_for_update.return_value = post

        await self.service.edit(post.id, self.author, None, None)

        self.assertEqual(post.text, None)

    async def test_edit_rejects_an_empty_post_without_a_video(self) -> None:
        post = self.make_post()
        self.posts.get_for_update.return_value = post

        with self.assertRaises(InvalidPostError):
            await self.service.edit(post.id, self.author, None, None)

    async def test_edit_rejects_removing_every_piece_of_content(self) -> None:
        post = self.make_post()
        self.posts.get_for_update.return_value = post
        self.photos.replace_attachments.return_value = ([], [])

        with self.assertRaises(InvalidPostError):
            await self.service.edit(post.id, self.author, None, [])

    async def test_edit_returns_details_for_the_author(self) -> None:
        post = self.make_post(text="old")
        unread_id = uuid4()
        self.posts.get_for_update.return_value = post
        self.posts.unread_comments.side_effect = lambda ids, reader: (
            {post.id: unread_id} if reader == self.author else {}
        )

        view = await self.service.edit(post.id, self.author, "new", None)

        self.assertEqual(view.unread_comment_id, unread_id)

    async def test_delete_marks_the_post_hidden_and_unpinned(self) -> None:
        post = self.make_post(text="old")
        self.posts.get_for_update.side_effect = [post, None]

        await self.service.delete(post.id, self.author)

        self.assertIs(post.pinned, False)
        self.assertIsNotNone(post.deleted_at)
        self.assertEqual(post.deleted_at.tzinfo, UTC)

    async def test_delete_keeps_an_already_visible_post(self) -> None:
        deleted = self.make_post(text="old")
        active = self.make_post(text="old")
        self.posts.get_for_update.side_effect = [deleted, active]

        await self.service.delete(deleted.id, self.author)

        self.photos.remove_post_files.assert_not_awaited()
        self.posts.remove.assert_not_awaited()

    async def test_pin_clears_the_previous_pin_for_the_same_post(self) -> None:
        post = self.make_post()
        self.posts.get_for_update.return_value = post

        await self.service.set_pin(post.id, enabled=True)

        self.posts.clear_other_pin.assert_awaited_once_with(post.id)
        self.assertIs(post.pinned, True)

    async def test_purge_counts_every_cleaned_post(self) -> None:
        first, second = self.make_post(), self.make_post()
        self.posts.lock_pending_deletions.return_value = [first, second]
        self.photos.remove_post_files.return_value = True

        self.assertEqual(await self.service.purge_deleted(), 2)

    async def test_purge_keeps_the_post_when_files_remain(self) -> None:
        post = self.make_post()
        self.posts.lock_pending_deletions.return_value = [post]
        self.photos.remove_post_files.return_value = False

        self.assertEqual(await self.service.purge_deleted(), 0)
        self.posts.remove.assert_not_awaited()

    async def test_default_paging_starts_at_the_first_page(self) -> None:
        first, second = self.make_post(), self.make_post()
        self.posts.list_visible.return_value = [first, second]

        page = await self.service.get_page(self.reader, limit=1)

        self.assertEqual((page.offset, page.next_offset), (0, 1))
        self.assertIsNone(page.next_cursor)
        self.assertEqual(page.items[0].id, first.id)
        self.posts.list_visible.assert_awaited_once_with(2, 0, pin_first=False)

    async def test_cursor_paging_has_no_offset(self) -> None:
        post = self.make_post()
        self.posts.list_visible_cursor.return_value = [post]

        page = await self.service.get_page(self.reader, limit=2, pagination="cursor")

        self.assertIsNone(page.offset)
        self.assertIsNone(page.next_offset)
        self.assertIsNone(page.next_cursor)

    async def test_cursor_continuation_keeps_the_boundary_and_pin(self) -> None:
        created = datetime(2025, 12, 30, 12, 0, tzinfo=UTC)
        posts = [self.make_post(pinned=True, created_at=created)] + [
            self.make_post(created_at=created) for _ in range(3)
        ]
        self.posts.list_visible_cursor.return_value = posts
        cursor = FeedCursor(
            snapshot=datetime(2026, 1, 1, tzinfo=UTC),
            after=(datetime(2025, 12, 29, tzinfo=UTC), uuid4()),
            pinned_id=uuid4(),
        )

        page_posts, next_token = await self.service.list_cursor(3, cursor.encode())

        self.assertEqual(page_posts, posts[:3])
        self.posts.list_visible_cursor.assert_awaited_once_with(
            4,
            snapshot=cursor.snapshot,
            after=cursor.after,
            pinned_id=cursor.pinned_id,
            first=False,
        )
        decoded = FeedCursor.decode(next_token)
        self.assertEqual(decoded.pinned_id, cursor.pinned_id)
        self.assertEqual(
            decoded.after, (posts[2].created_at.astimezone(UTC), posts[2].id)
        )

    async def test_replacing_a_video_queues_the_old_key_for_cleanup(self) -> None:
        old_key, new_key = uuid4(), uuid4()
        post = self.make_post(
            video_key=old_key,
            video_content_type="video/mp4",
            video_size_bytes=None,
            video_duration_ms=1,
        )
        self.posts.get_for_update.return_value = post
        self.photos.replace_attachments.return_value = ([], [])
        self.videos.update_attachment.return_value = old_key

        await self.service.edit(post.id, self.author, None, [], video_id=new_key)

        detached, _ = self.posts.queue_media_cleanup.call_args.args
        self.assertEqual(detached, {old_key: (0, True)})

    async def test_memories_are_never_marked_as_new(self) -> None:
        seen = datetime(2026, 1, 1, tzinfo=UTC)
        post = self.make_post(created_at=seen + timedelta(days=1))
        self.posts.list_memories.return_value = [post]

        page = await self.service.get_page(
            self.reader, limit=10, day=date(2026, 1, 1), seen_through=seen
        )

        self.assertIs(page.items[0].is_new, False)

    async def test_search_keeps_the_event_date_and_normalises_time(self) -> None:
        created = datetime(2026, 1, 1, 12, 0, tzinfo=timezone(timedelta(hours=3)))
        self.posts.search.return_value = [
            (uuid4(), "short text", date(2026, 2, 3), created)
        ]

        result = await self.service.search(
            q="text",
            date_from=None,
            date_to=None,
            album_id=None,
            limit=10,
            offset=0,
        )

        hit = result.items[0]
        self.assertEqual(hit.event_date, date(2026, 2, 3))
        self.assertEqual(hit.created_at, datetime(2026, 1, 1, 9, 0, tzinfo=UTC))
        self.assertIs(hit.created_at.tzinfo, UTC)

    async def test_search_excerpt_is_case_insensitive(self) -> None:
        text = "a" * 300 + " TERM " + "b" * 10
        self.posts.search.return_value = [(uuid4(), text, None, datetime.now(UTC))]

        result = await self.service.search(
            q="term",
            date_from=None,
            date_to=None,
            album_id=None,
            limit=10,
            offset=0,
        )

        self.assertIn("TERM", result.items[0].text)

    def test_nul_byte_is_rejected(self) -> None:
        with self.assertRaises(InvalidPostError):
            _post_text("a\x00b")
