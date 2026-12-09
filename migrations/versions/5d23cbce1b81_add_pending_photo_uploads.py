"""Add pending photo uploads."""

import sqlalchemy as sa
from alembic import op

revision = "5d23cbce1b81"
down_revision = "170cde98bb3f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "photo_uploads",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("storage_key", sa.Uuid(), nullable=False, unique=True),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 20000000", name="ck_photo_uploads_size"
        ),
    )
    op.create_index("ix_photo_uploads_owner_id", "photo_uploads", ["owner_id"])
    op.create_index("ix_photo_uploads_expires_at", "photo_uploads", ["expires_at"])


def downgrade() -> None:
    op.drop_table("photo_uploads")
