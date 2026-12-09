"""Add pending video uploads."""

import sqlalchemy as sa
from alembic import op

revision = "97ded9aac43a"
down_revision = "5d23cbce1b81"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "video_uploads",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 20000000", name="ck_video_uploads_size"
        ),
    )
    op.create_index("ix_video_uploads_owner_id", "video_uploads", ["owner_id"])
    op.create_index("ix_video_uploads_expires_at", "video_uploads", ["expires_at"])


def downgrade() -> None:
    op.drop_table("video_uploads")
