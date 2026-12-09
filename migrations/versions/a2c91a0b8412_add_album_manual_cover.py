"""Allow a manually chosen cover photo on an album."""

import sqlalchemy as sa
from alembic import op

revision = "a2c91a0b8412"
down_revision = "f3c7ef459ca1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("albums", sa.Column("cover_photo_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_albums_cover_photo_id",
        "albums",
        "post_photos",
        ["cover_photo_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_albums_cover_photo_id", "albums", type_="foreignkey")
    op.drop_column("albums", "cover_photo_id")
