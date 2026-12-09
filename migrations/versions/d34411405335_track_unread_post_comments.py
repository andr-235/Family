"""Track unread post comments."""

import sqlalchemy as sa
from alembic import op

revision = "d34411405335"
down_revision = "942d4267c5b8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "post_comments",
        sa.Column(
            "read_by_other", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
    )
    op.alter_column("post_comments", "read_by_other", server_default=sa.false())


def downgrade() -> None:
    op.drop_column("post_comments", "read_by_other")
