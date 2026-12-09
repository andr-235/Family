"""Track exact photo fingerprints for the archive."""

import sqlalchemy as sa
from alembic import op

revision = "f3c7ef459ca1"
down_revision = "a947db2c5e19"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("post_photos", sa.Column("sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("post_photos", "sha256")
