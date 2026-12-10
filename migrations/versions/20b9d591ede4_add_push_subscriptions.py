"""Add Web Push subscriptions scoped to login sessions."""

import sqlalchemy as sa
from alembic import op

revision = "20b9d591ede4"
down_revision = "9de480aa76bc"


def upgrade() -> None:
    op.create_table(
        "push_subscriptions",
        sa.Column(
            "session_id",
            sa.Uuid(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("endpoint", sa.Text(), nullable=False, unique=True),
        sa.Column("p256dh", sa.Text(), nullable=False),
        sa.Column("auth", sa.Text(), nullable=False),
        sa.Column("muted_until", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("push_subscriptions")
