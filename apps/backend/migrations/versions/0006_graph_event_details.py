"""Снимки объектов и связей в журнале изменений."""

import sqlalchemy as sa
from alembic import op

revision = "0006_graph_event_details"
down_revision = "0005_graph_revisions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("events", sa.Column("details", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("events") as batch:
        batch.drop_column("details")
