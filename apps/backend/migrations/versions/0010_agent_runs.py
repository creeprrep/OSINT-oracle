"""Сохранённые результаты анализа агентов."""

import sqlalchemy as sa
from alembic import op

revision = "0010_agent_runs"
down_revision = "0009_chat_messages"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("agent", sa.String(30), nullable=False),
        sa.Column("instruction", sa.Text(), nullable=False),
        sa.Column("result", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_agent_runs_case_id", "agent_runs", ["case_id"])


def downgrade():
    op.drop_index("ix_agent_runs_case_id", table_name="agent_runs")
    op.drop_table("agent_runs")
