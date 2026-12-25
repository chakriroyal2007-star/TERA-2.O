"""Track who confirmed capacity and enforce valid bed totals for new writes."""

import sqlalchemy as sa
from alembic import op

revision = "0041"
down_revision = "0040"


def upgrade():
    op.add_column("capacities", sa.Column("confirmed_at", sa.DateTime(timezone=True)))
    op.add_column("capacities", sa.Column("confirmed_by_id", sa.String(36), sa.ForeignKey("users.id")))
    # Preserve legacy rows. The constraint still applies to every new write.
    op.execute(sa.text(
        "ALTER TABLE capacities ADD CONSTRAINT capacity_within_total "
        "CHECK (occupied + reserved + out_of_service <= total) NOT VALID"
    ))


def downgrade():
    op.drop_constraint("capacity_within_total", "capacities", type_="check")
    op.drop_column("capacities", "confirmed_by_id")
    op.drop_column("capacities", "confirmed_at")
