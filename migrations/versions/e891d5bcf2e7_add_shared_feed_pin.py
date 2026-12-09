"""Allow one shared pinned post."""

import sqlalchemy as sa
from alembic import op

revision = "e891d5bcf2e7"
down_revision = "d34411405335"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "posts",
        sa.Column("pinned", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.create_index(
        "uq_posts_one_pin",
        "posts",
        ["pinned"],
        unique=True,
        postgresql_where=sa.text("pinned"),
    )


def downgrade() -> None:
    op.drop_index("uq_posts_one_pin", table_name="posts")
    op.drop_column("posts", "pinned")
