"""Record who the citizen is reporting for when they specify it."""

import sqlalchemy as sa
from alembic import op

revision = "0047"
down_revision = "0046"


def upgrade():
    op.add_column("incidents", sa.Column("reporting_for", sa.String(16), nullable=True))
    op.create_check_constraint(
        "incident_reporting_for_valid", "incidents",
        "reporting_for IN ('self', 'nearby', 'elsewhere')",
    )


def downgrade():
    op.drop_constraint("incident_reporting_for_valid", "incidents", type_="check")
    op.drop_column("incidents", "reporting_for")
