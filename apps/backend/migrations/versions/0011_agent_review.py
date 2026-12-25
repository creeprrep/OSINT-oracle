"""Статус ручной проверки результатов анализа."""

import sqlalchemy as sa
from alembic import op

revision = "0011_agent_review"
down_revision = "0010_agent_runs"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "agent_runs",
        sa.Column("review_status", sa.String(20), nullable=False, server_default="pending"),
    )


def downgrade():
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_column("review_status")
