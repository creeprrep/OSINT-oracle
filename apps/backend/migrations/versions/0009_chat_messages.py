"""История чата расследования."""

import sqlalchemy as sa
from alembic import op

revision = "0009_chat_messages"
down_revision = "0008_task_logs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_chat_messages_case_id", "chat_messages", ["case_id"])


def downgrade():
    op.drop_index("ix_chat_messages_case_id", table_name="chat_messages")
    op.drop_table("chat_messages")
