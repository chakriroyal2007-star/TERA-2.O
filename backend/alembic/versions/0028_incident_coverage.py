"""Persist the coverage assessment made when a report was received."""

from alembic import op
import sqlalchemy as sa

revision = "0028"
down_revision = "0027"


def upgrade():
    op.add_column("incidents", sa.Column("intake_coverage", sa.String(20), nullable=True))
    op.create_check_constraint(
        "intake_coverage_status", "incidents",
        "intake_coverage IN ('covered', 'outside', 'location_unknown')",
    )


def downgrade():
    op.drop_constraint("intake_coverage_status", "incidents", type_="check")
    op.drop_column("incidents", "intake_coverage")
