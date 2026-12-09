from contextlib import closing
from itertools import product
from sqlite3 import IntegrityError, connect
from unittest import TestCase

from sqlalchemy import CheckConstraint
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.models.post import Post


class PostVideoConstraintTest(TestCase):
    def test_postgresql_ddl_declares_video_attachment_check(self) -> None:
        ddl = str(CreateTable(Post.__table__).compile(dialect=postgresql.dialect()))
        self.assertIn("CONSTRAINT ck_posts_video_attachment CHECK", ddl)

    def test_check_accepts_complete_attachments_only(self) -> None:
        constraint = next(
            item
            for item in Post.__table__.constraints
            if isinstance(item, CheckConstraint)
            and item.name == "ck_posts_video_attachment"
        )
        with closing(connect(":memory:")) as db:
            db.execute(f"""
                CREATE TABLE test_video (
                    video_key TEXT,
                    video_content_type TEXT,
                    video_size_bytes INTEGER,
                    video_duration_ms INTEGER,
                    CHECK ({constraint.sqltext})
                )
            """)
            statement = "INSERT INTO test_video VALUES (?, ?, ?, ?)"
            valid_attachment = ("file", "video/mp4", 1, 1)
            db.execute(statement, valid_attachment)
            db.execute(statement, ("file", "video/webm", 20_000_000, 30_000))
            db.execute(statement, (None, None, None, None))

            for mask in product((False, True), repeat=4):
                if all(mask) or not any(mask):
                    continue
                partial = tuple(
                    value if present else None
                    for value, present in zip(valid_attachment, mask, strict=True)
                )
                with self.subTest(partial=partial), self.assertRaises(IntegrityError):
                    db.execute(statement, partial)

            for invalid in (
                ("file", "video/avi", 1, 1),
                ("file", "video/mp4", 0, 1),
                ("file", "video/mp4", 20_000_001, 1),
                ("file", "video/mp4", 1, 0),
                ("file", "video/mp4", 1, 30_001),
            ):
                with self.subTest(invalid=invalid), self.assertRaises(IntegrityError):
                    db.execute(statement, invalid)
