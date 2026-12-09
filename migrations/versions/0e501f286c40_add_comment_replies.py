"""Add comment replies."""

import sqlalchemy as sa
from alembic import op

revision = "0e501f286c40"
down_revision = "b425af0d2f19"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "post_comments",
        sa.Column("reply_to_id", sa.Uuid(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("post_comments", "reply_to_id")
