from datetime import UTC, datetime
from unittest import TestCase
from uuid import uuid4

from app.models.post import Post
from app.models.post_photo import PostPhoto
from app.services.post_views import PhotoView, PostView, VideoView


def post(**overrides) -> Post:
    values = {
        "id": uuid4(),
        "author_id": uuid4(),
        "text": "text",
        "created_at": datetime.now(UTC),
    }
    values.update(overrides)
    return Post(**values)


class PostViewTest(TestCase):
    def test_photo_digest_overrides_only_matching_photos(self) -> None:
        first = PostPhoto(
            id=uuid4(),
            storage_key=uuid4(),
            position=1,
            content_type="image/png",
            size_bytes=1,
            sha256="stored-first",
        )
        second = PostPhoto(
            id=uuid4(),
            storage_key=uuid4(),
            position=2,
            content_type="image/jpeg",
            size_bytes=1,
            sha256="stored-second",
        )

        view = PostView.from_post(
            post(photos=[first, second]), digests={first.id: "computed-first"}
        )

        self.assertEqual(
            view.attachments,
            [
                PhotoView(first.id, 1, "image/png", "computed-first"),
                PhotoView(second.id, 2, "image/jpeg", "stored-second"),
            ],
        )

    def test_video_requires_every_metadata_field(self) -> None:
        metadata = {
            "video_key": uuid4(),
            "video_content_type": "video/mp4",
            "video_size_bytes": 10,
            "video_duration_ms": 20,
        }
        complete = post(**metadata)
        self.assertEqual(
            PostView.from_post(complete).attachments,
            [
                VideoView(
                    metadata["video_key"],
                    "video/mp4",
                    10,
                    20,
                )
            ],
        )

        for field_name in (
            "video_key",
            "video_content_type",
            "video_size_bytes",
            "video_duration_ms",
        ):
            with self.subTest(missing=field_name):
                incomplete = post(**{**metadata, field_name: None})
                self.assertEqual(PostView.from_post(incomplete).attachments, [])

    def test_comment_ids_default_to_an_empty_list(self) -> None:
        source = post()

        self.assertEqual(PostView.from_post(source).comment_ids, [])
        comment_id = uuid4()
        self.assertEqual(
            PostView.from_post(source, comment_ids=[comment_id]).comment_ids,
            [comment_id],
        )
