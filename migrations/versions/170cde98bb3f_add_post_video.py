"""Add one optional video per post."""

import sqlalchemy as sa
from alembic import op

revision = "170cde98bb3f"
down_revision = "141baf9c207e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("posts", sa.Column("video_key", sa.Uuid()))
    op.add_column("posts", sa.Column("video_content_type", sa.String(10)))
    op.add_column("posts", sa.Column("video_size_bytes", sa.Integer()))
    op.add_column("posts", sa.Column("video_duration_ms", sa.Integer()))


def downgrade() -> None:
    op.drop_column("posts", "video_duration_ms")
    op.drop_column("posts", "video_size_bytes")
    op.drop_column("posts", "video_content_type")
    op.drop_column("posts", "video_key")
