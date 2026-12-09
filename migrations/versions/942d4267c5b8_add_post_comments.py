"""Add post comments."""

import sqlalchemy as sa
from alembic import op

revision = "942d4267c5b8"
down_revision = "ac817a7e8718"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "post_comments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "post_id",
            sa.Uuid(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "char_length(text) BETWEEN 1 AND 1000",
            name="ck_post_comments_text_length",
        ),
    )
    op.create_index(
        "ix_post_comments_post_order", "post_comments", ["post_id", "created_at", "id"]
    )


def downgrade() -> None:
    op.drop_table("post_comments")
