"""Отметка применения проверенных предложений графа."""

import sqlalchemy as sa
from alembic import op

revision = "0013_graph_apply"
down_revision = "0012_chat_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_runs", sa.Column("graph_applied_at", sa.String(40), nullable=True))


def downgrade():
    with op.batch_alter_table("agent_runs") as batch:
        batch.drop_column("graph_applied_at")
