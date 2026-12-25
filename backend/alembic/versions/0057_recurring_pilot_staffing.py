"""Add optional weekly staffed hours to a pilot service area."""

from alembic import op
import sqlalchemy as sa

revision = "0057"
down_revision = "0056"


def upgrade():
    op.add_column("pilot_service_areas", sa.Column("staffing_timezone", sa.String(80)))
    op.add_column("pilot_service_areas", sa.Column("weekly_staffing", sa.JSON()))


def downgrade():
    op.drop_column("pilot_service_areas", "weekly_staffing")
    op.drop_column("pilot_service_areas", "staffing_timezone")
