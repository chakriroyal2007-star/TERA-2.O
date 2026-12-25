"""Set a finite validity period for full-access tracking codes."""

import sqlalchemy as sa
from alembic import op

revision = "0049"
down_revision = "0048"


def upgrade():
    op.add_column("incidents", sa.Column("tracking_expires_at", sa.DateTime(timezone=True)))
    op.execute("UPDATE incidents SET tracking_expires_at = CURRENT_TIMESTAMP + INTERVAL '30 days'")
    op.alter_column("incidents", "tracking_expires_at", nullable=False)


def downgrade():
    op.drop_column("incidents", "tracking_expires_at")
