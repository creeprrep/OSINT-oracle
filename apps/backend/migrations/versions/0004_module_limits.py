"""Настройки времени и частоты модулей."""

import sqlalchemy as sa
from alembic import op

revision = "0004_module_limits"
down_revision = "0003_intelligence"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "module_settings",
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="45"),
    )
    op.add_column(
        "module_settings",
        sa.Column("rate_limit_seconds", sa.Integer(), nullable=False, server_default="1"),
    )


def downgrade():
    with op.batch_alter_table("module_settings") as batch:
        batch.drop_column("rate_limit_seconds")
        batch.drop_column("timeout_seconds")
