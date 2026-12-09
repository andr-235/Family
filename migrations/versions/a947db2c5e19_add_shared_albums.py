"""Add shared albums and one album assignment per post."""

import sqlalchemy as sa
from alembic import op

revision = "a947db2c5e19"
down_revision = "1d96ea40cb17"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "albums",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(length=80), nullable=False),
    )
    op.create_table(
        "album_posts",
        sa.Column("post_id", sa.Uuid(), primary_key=True),
        sa.Column("album_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["album_id"], ["albums.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_album_posts_album_id", "album_posts", ["album_id"])


def downgrade() -> None:
    op.drop_index("ix_album_posts_album_id", table_name="album_posts")
    op.drop_table("album_posts")
    op.drop_table("albums")
