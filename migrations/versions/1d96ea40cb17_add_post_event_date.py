"""add post event date

Revision ID: 1d96ea40cb17
Revises: e891d5bcf2e7
Create Date: 2026-12-09 11:36:08.572005

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "1d96ea40cb17"
down_revision = "e891d5bcf2e7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("posts", sa.Column("event_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("posts", "event_date")
