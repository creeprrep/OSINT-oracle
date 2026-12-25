"""Ссылки сообщений чата на записи дела."""

import sqlalchemy as sa
from alembic import op

revision = "0012_chat_sources"
down_revision = "0011_agent_review"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "chat_messages", sa.Column("source_ids", sa.JSON(), nullable=False, server_default="[]")
    )


def downgrade():
    op.drop_column("chat_messages", "source_ids")
