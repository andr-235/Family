"""Add a queue for files detached from posts."""

import sqlalchemy as sa
from alembic import op

revision = "8aba22c42657"
down_revision = "24c4e6bd3ff2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "media_cleanup",
        sa.Column("storage_key", sa.Uuid(), primary_key=True),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("is_video", sa.Boolean(), nullable=False),
        sa.Column("attempted_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_media_cleanup_attempted_at", "media_cleanup", ["attempted_at"])


def downgrade() -> None:
    op.drop_table("media_cleanup")
