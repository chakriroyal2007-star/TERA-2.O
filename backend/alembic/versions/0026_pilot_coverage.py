"""Add independently activated pilot coverage windows."""

from alembic import op
import sqlalchemy as sa

revision = "0026"
down_revision = "0025"


def upgrade():
    op.create_table(
        "pilot_service_areas",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id"), primary_key=True),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("radius_km", sa.Float(), nullable=False),
        sa.Column("staffed_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("staffed_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("approval_reference", sa.String(200), nullable=False),
        sa.CheckConstraint("staffed_until > staffed_from", name="pilot_staffed_window"),
        sa.CheckConstraint("radius_km > 0 AND radius_km <= 100", name="pilot_coverage_radius"),
    )


def downgrade():
    op.drop_table("pilot_service_areas")
