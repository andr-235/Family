"""Add display names and private avatar data."""

import sqlalchemy as sa
from alembic import op

revision = "141baf9c207e"
down_revision = "da9183aa590b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("accounts", sa.Column("display_name", sa.String(length=60)))
    op.create_table(
        "profile_avatars",
        sa.Column("account_id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.Uuid(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.CheckConstraint(
            "octet_length(content) BETWEEN 1 AND 262144",
            name="ck_profile_avatars_content_size",
        ),
    )


def downgrade() -> None:
    op.drop_table("profile_avatars")
    op.drop_column("accounts", "display_name")
