"""Create the shared family chat."""

import sqlalchemy as sa
from alembic import op

revision = "9de480aa76bc"
down_revision = "6f91b32eac04"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("author_id", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "position", sa.BigInteger(), sa.Identity(), unique=True, nullable=False
        ),
        sa.Column("text", sa.Text()),
        sa.Column("reply_to_id", sa.Uuid(), sa.ForeignKey("chat_messages.id")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("edited_at", sa.DateTime(timezone=True)),
        sa.Column("deleted_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("reply_to_id != id", name="ck_chat_messages_no_self_reply"),
    )
    op.create_table(
        "chat_message_attachments",
        sa.Column(
            "message_id",
            sa.Uuid(),
            sa.ForeignKey("chat_messages.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("position", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(5), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("storage_key", sa.Uuid(), unique=True, nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer()),
        sa.UniqueConstraint("type", "id", name="uq_chat_attachment_media"),
        sa.CheckConstraint(
            "position BETWEEN 1 AND 10", name="ck_chat_attachment_position"
        ),
        sa.CheckConstraint(
            "(type = 'photo' AND duration_ms IS NULL) OR "
            "(type = 'video' AND duration_ms IS NOT NULL AND "
            "duration_ms BETWEEN 1 AND 30000 AND position = 1)",
            name="ck_chat_attachment_type",
        ),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 20000000", name="ck_chat_attachment_size"
        ),
    )
    op.create_table(
        "chat_reads",
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "last_read_position",
            sa.BigInteger(),
            sa.ForeignKey("chat_messages.position"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.execute(
        "LOCK TABLE chat_messages, chat_message_attachments, chat_reads "
        "IN ACCESS EXCLUSIVE MODE NOWAIT"
    )
    op.execute(
        """
        DO $guard$
        BEGIN
            IF EXISTS (SELECT 1 FROM chat_messages) THEN
                RAISE EXCEPTION 'Cannot downgrade: chat history exists. Use a backup.';
            END IF;
        END;
        $guard$
        """
    )
    op.drop_table("chat_reads")
    op.drop_table("chat_message_attachments")
    op.drop_table("chat_messages")
