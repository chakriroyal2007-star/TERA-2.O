"""Record approved hospital relationships for pilot organizations."""

from alembic import op
import sqlalchemy as sa

revision = "0060"
down_revision = "0059"


def upgrade():
    op.create_table(
        "pilot_receiving_hospitals",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("pilot_service_areas.organization_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("hospital_id", sa.String(36), sa.ForeignKey("hospitals.id"), primary_key=True),
    )


def downgrade():
    op.drop_table("pilot_receiving_hospitals")
