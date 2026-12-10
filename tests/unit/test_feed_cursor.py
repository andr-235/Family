import json
from base64 import urlsafe_b64encode
from datetime import UTC, datetime, timedelta
from unittest import TestCase
from uuid import UUID

from app.services.feed_cursor import FeedCursor

SNAPSHOT = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
AFTER_ID = UUID("b7bc09f8-8b0a-f4fe-5c9c-461ecd146c62")
PINNED_ID = UUID("25b0e463-afed-5962-3f81-b2e478799efe")


def _token(payload: dict) -> str:
    return urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")


class FeedCursorRoundTripTest(TestCase):
    def test_round_trip_keeps_every_field(self) -> None:
        cursor = FeedCursor(
            snapshot=SNAPSHOT,
            after=(SNAPSHOT - timedelta(minutes=5), AFTER_ID),
            pinned_id=PINNED_ID,
        )

        self.assertEqual(FeedCursor.decode(cursor.encode()), cursor)

    def test_token_is_compact_ascii_text(self) -> None:
        token = FeedCursor(snapshot=SNAPSHOT).encode()

        self.assertTrue(token.isascii())
        self.assertNotIn("=", token)
        self.assertEqual(FeedCursor.decode(token).snapshot, SNAPSHOT)

    def test_decode_restores_padding_for_three_character_remainder(self) -> None:
        # A token issued by encode() must stay decodable after deployment.
        token = (
            "eyJ2ZXJzaW9uIjoxLCJzbmFwc2hvdCI6IjIwMzAtMDEtMDJUMDM6MDQ6MDVa"
            "IiwiYWZ0ZXIiOm51bGwsInBpbm5lZF9pZCI6bnVsbH0"
        )
        self.assertEqual(len(token) % 4, 3)

        self.assertEqual(FeedCursor.decode(token).snapshot, SNAPSHOT)


class FeedCursorValidationTest(TestCase):
    def test_decode_rejects_non_base64_characters(self) -> None:
        token = FeedCursor(snapshot=SNAPSHOT).encode()
        broken = token[:10] + "!!!!" + token[10:]

        with self.assertRaises(ValueError):
            FeedCursor.decode(broken)

    def test_decode_rejects_malformed_tokens(self) -> None:
        for token in ("", "a", "eyJ9", "%%%%"):
            with self.subTest(token=token), self.assertRaises(ValueError):
                FeedCursor.decode(token)

    def test_decode_rejects_unknown_fields(self) -> None:
        token = _token({"snapshot": "2030-01-02T03:04:05Z", "unexpected": True})

        with self.assertRaises(ValueError):
            FeedCursor.decode(token)

    def test_decode_rejects_unknown_version(self) -> None:
        token = _token({"version": 2, "snapshot": "2030-01-02T03:04:05Z"})

        with self.assertRaises(ValueError):
            FeedCursor.decode(token)

    def test_decode_accepts_payload_without_optional_fields(self) -> None:
        cursor = FeedCursor.decode(_token({"snapshot": "2030-01-02T03:04:05Z"}))

        self.assertEqual(cursor.version, 1)
        self.assertEqual(cursor.snapshot, SNAPSHOT)
        self.assertIsNone(cursor.after)
        self.assertIsNone(cursor.pinned_id)

    def test_decode_rejects_snapshot_outside_utc(self) -> None:
        token = _token({"snapshot": "2030-01-02T06:04:05+03:00"})

        with self.assertRaises(ValueError):
            FeedCursor.decode(token)

    def test_decode_rejects_after_outside_utc(self) -> None:
        token = _token(
            {
                "snapshot": "2030-01-02T03:04:05Z",
                "after": ["2030-01-02T05:00:00+03:00", str(AFTER_ID)],
            }
        )

        with self.assertRaises(ValueError):
            FeedCursor.decode(token)

    def test_decode_rejects_after_that_is_ahead_of_snapshot(self) -> None:
        token = _token(
            {
                "snapshot": "2030-01-02T03:04:05Z",
                "after": ["2030-01-02T03:04:06Z", str(AFTER_ID)],
            }
        )

        with self.assertRaises(ValueError):
            FeedCursor.decode(token)

    def test_decode_accepts_after_equal_to_snapshot(self) -> None:
        token = _token(
            {
                "snapshot": "2030-01-02T03:04:05Z",
                "after": ["2030-01-02T03:04:05Z", str(AFTER_ID)],
            }
        )

        self.assertEqual(FeedCursor.decode(token).after, (SNAPSHOT, AFTER_ID))

    def test_decode_accepts_after_before_snapshot(self) -> None:
        token = _token(
            {
                "snapshot": "2030-01-02T03:04:05Z",
                "after": ["2030-01-02T02:04:05Z", str(AFTER_ID)],
            }
        )

        self.assertLess(FeedCursor.decode(token).after[0], SNAPSHOT)
