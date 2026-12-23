"""Хранение задач исследований."""

import sqlalchemy as sa
from alembic import op

revision = "0007_investigation_tasks"
down_revision = "0006_graph_event_details"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "investigation_tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("module", sa.String(40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("error", sa.Text(), nullable=False),
        sa.Column(
            "observation_id", sa.String(36), sa.ForeignKey("observations.id", ondelete="SET NULL")
        ),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.Column("updated_at", sa.String(40), nullable=False),
    )
    op.create_index("ix_investigation_tasks_case_id", "investigation_tasks", ["case_id"])
    op.create_index("ix_investigation_tasks_status", "investigation_tasks", ["status"])


def downgrade():
    op.drop_index("ix_investigation_tasks_status", table_name="investigation_tasks")
    op.drop_index("ix_investigation_tasks_case_id", table_name="investigation_tasks")
    op.drop_table("investigation_tasks")
