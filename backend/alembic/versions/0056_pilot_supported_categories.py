"""Record emergency categories approved for each pilot service area."""

from alembic import op
import sqlalchemy as sa

revision = "0056"
down_revision = "0055"


def upgrade():
    op.add_column("pilot_service_areas", sa.Column("supported_categories", sa.JSON()))


def downgrade():
    op.drop_column("pilot_service_areas", "supported_categories")
