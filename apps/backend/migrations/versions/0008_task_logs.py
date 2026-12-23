"""Журнал выполнения задач."""

import sqlalchemy as sa
from alembic import op

revision = "0008_task_logs"
down_revision = "0007_investigation_tasks"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "task_logs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "task_id",
            sa.String(36),
            sa.ForeignKey("investigation_tasks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_task_logs_task_id", "task_logs", ["task_id"])


def downgrade():
    op.drop_index("ix_task_logs_task_id", table_name="task_logs")
    op.drop_table("task_logs")
