"""Store each account's personal post favorites."""

import sqlalchemy as sa
from alembic import op

revision = "b425af0d2f19"
down_revision = "a2c91a0b8412"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "post_favorites",
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column(
            "saved_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("account_id", "post_id"),
    )
    op.create_index("ix_post_favorites_post_id", "post_favorites", ["post_id"])
    op.create_index(
        "ix_post_favorites_account_saved",
        "post_favorites",
        ["account_id", sa.text("saved_at DESC"), sa.text("post_id DESC")],
    )


def downgrade() -> None:
    op.drop_table("post_favorites")
