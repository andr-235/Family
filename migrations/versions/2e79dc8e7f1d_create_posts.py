"""Create posts and post photos."""

import sqlalchemy as sa
from alembic import op

revision = "2e79dc8e7f1d"
down_revision = "2e8adb075df4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "posts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("text", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
    )
    op.create_index(
        "ix_posts_feed",
        "posts",
        [sa.text("created_at DESC"), sa.text("id DESC")],
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "post_photos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "post_id",
            sa.Uuid(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.Uuid(), nullable=False, unique=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.UniqueConstraint(
            "post_id",
            "position",
            name="uq_post_photos_position",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.CheckConstraint("position BETWEEN 1 AND 10", name="ck_post_photos_position"),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 20000000", name="ck_post_photos_size"
        ),
    )


def downgrade() -> None:
    op.drop_table("post_photos")
    op.drop_index("ix_posts_feed", table_name="posts")
    op.drop_table("posts")
