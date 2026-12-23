"""Сохранённые раскладки графа."""

import sqlalchemy as sa
from alembic import op

revision = "0005_graph_revisions"
down_revision = "0004_module_limits"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "graph_revisions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "case_id", sa.String(36), sa.ForeignKey("cases.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("state", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.String(40), nullable=False),
        sa.UniqueConstraint("case_id", "revision"),
    )
    op.create_index("ix_graph_revisions_case_id", "graph_revisions", ["case_id"])


def downgrade():
    op.drop_index("ix_graph_revisions_case_id", table_name="graph_revisions")
    op.drop_table("graph_revisions")
