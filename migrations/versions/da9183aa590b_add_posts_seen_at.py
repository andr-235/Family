"""Store the last acknowledged post timestamp for each account."""

import sqlalchemy as sa
from alembic import op

revision = "da9183aa590b"
down_revision = "0e501f286c40"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("posts_seen_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("accounts", "posts_seen_at")
