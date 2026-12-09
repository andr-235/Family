"""Move legacy post hearts into post likes."""

import sqlalchemy as sa
from alembic import op

revision = "24c4e6bd3ff2"
down_revision = "97ded9aac43a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("LOCK TABLE posts IN ACCESS EXCLUSIVE MODE")
    op.create_table(
        "post_likes",
        sa.Column(
            "post_id",
            sa.Uuid(),
            sa.ForeignKey("posts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("type", sa.String(10), nullable=False),
        sa.CheckConstraint(
            "type IN ('like', 'laugh', 'wow', 'sad')",
            name="ck_post_likes_type",
        ),
    )
    op.create_index("ix_post_likes_account_id", "post_likes", ["account_id"])
    op.execute(
        "INSERT INTO post_likes (post_id, account_id, type) "
        "SELECT id, hearted_by, 'like' FROM posts WHERE hearted_by IS NOT NULL"
    )
    op.drop_constraint("ck_posts_heart_not_author", "posts", type_="check")
    op.drop_constraint("fk_posts_hearted_by", "posts", type_="foreignkey")
    op.drop_column("posts", "hearted_by")


def downgrade() -> None:
    op.execute("LOCK TABLE posts, post_likes IN ACCESS EXCLUSIVE MODE")
    op.execute(
        "DO $$ BEGIN "
        "IF EXISTS (SELECT 1 FROM post_likes WHERE type <> 'like') THEN "
        "RAISE EXCEPTION 'Cannot downgrade while non-standard post likes exist'; "
        "END IF; END $$"
    )
    op.add_column("posts", sa.Column("hearted_by", sa.Uuid(), nullable=True))
    op.execute(
        "UPDATE posts SET hearted_by = ("
        "SELECT account_id FROM post_likes "
        "WHERE post_id = posts.id AND type = 'like')"
    )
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
    op.drop_table("post_likes")
