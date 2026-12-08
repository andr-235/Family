"""Create the invitations table."""

import sqlalchemy as sa
from alembic import op

revision = "2e8adb075df4"
down_revision = "9f6787e0c0ce"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "invitations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_by", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False
        ),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("expires_at > created_at", name="ck_invitations_expires_at"),
    )


def downgrade() -> None:
    op.drop_table("invitations")
