"""Allow verified accounts to save private tracking recovery access."""

import sqlalchemy as sa
from alembic import op

revision = "0050"
down_revision = "0049"


def upgrade():
    op.add_column("incidents", sa.Column("tracking_owner_id", sa.String(36)))
    op.create_foreign_key(
        "incident_tracking_owner", "incidents", "users", ["tracking_owner_id"], ["id"], ondelete="SET NULL",
    )
    op.create_index("ix_incidents_tracking_owner_id", "incidents", ["tracking_owner_id"])


def downgrade():
    op.drop_index("ix_incidents_tracking_owner_id", table_name="incidents")
    op.drop_constraint("incident_tracking_owner", "incidents", type_="foreignkey")
    op.drop_column("incidents", "tracking_owner_id")
