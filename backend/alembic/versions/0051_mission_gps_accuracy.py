"""Keep accuracy paired with the latest mission GPS fix."""

import sqlalchemy as sa
from alembic import op

revision = "0051"
down_revision = "0050"


def upgrade():
    op.add_column("missions", sa.Column("location_accuracy_meters", sa.Float()))


def downgrade():
    op.drop_column("missions", "location_accuracy_meters")
