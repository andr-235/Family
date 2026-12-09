"""Require a consistent video attachment on posts.

PostgreSQL validates existing rows when adding the check. This migration does
not alter stored attachments if validation fails.
"""

from alembic import op

revision = "6f91b32eac04"
down_revision = "8aba22c42657"
branch_labels = None
depends_on = None

VIDEO_ATTACHMENT_CHECK = """
(
    video_key IS NULL
    AND video_content_type IS NULL
    AND video_size_bytes IS NULL
    AND video_duration_ms IS NULL
)
OR (
    video_key IS NOT NULL
    AND video_content_type IS NOT NULL
    AND video_size_bytes IS NOT NULL
    AND video_duration_ms IS NOT NULL
    AND video_content_type IN ('video/mp4', 'video/webm')
    AND video_size_bytes BETWEEN 1 AND 20000000
    AND video_duration_ms BETWEEN 1 AND 30000
)
""".strip()


def upgrade() -> None:
    op.create_check_constraint(
        "ck_posts_video_attachment", "posts", VIDEO_ATTACHMENT_CHECK
    )


def downgrade() -> None:
    op.drop_constraint("ck_posts_video_attachment", "posts", type_="check")
