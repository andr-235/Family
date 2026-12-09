"""Add post hearts."""

import sqlalchemy as sa
from alembic import op

revision = "ac817a7e8718"
down_revision = "2e79dc8e7f1d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("posts", sa.Column("hearted_by", sa.Uuid()))
    op.create_foreign_key(
        "fk_posts_hearted_by",
        "posts",
        "accounts",
        ["hearted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_posts_heart_not_author", "posts", "hearted_by <> author_id"
    )


def downgrade() -> None:
    op.drop_constraint("ck_posts_heart_not_author", "posts", type_="check")
    op.drop_constraint("fk_posts_hearted_by", "posts", type_="foreignkey")
    op.drop_column("posts", "hearted_by")
