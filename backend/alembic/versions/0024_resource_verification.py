"""Require explicit resource verification and valid bed accounting.

Revision ID: 0024
Revises: 0023
"""
from alembic import op
import sqlalchemy as sa

revision = "0024"
down_revision = "0023"


def upgrade():
    op.add_column("ambulances", sa.Column("verification_status", sa.String(24), nullable=True))
    op.add_column("ambulances", sa.Column("equipment", sa.JSON(), nullable=True))
    op.add_column("ambulances", sa.Column("operating_region", sa.String(120), nullable=True))
    op.add_column("ambulances", sa.Column("vehicle_document_ref", sa.String(255), nullable=True))
    # Existing resources retain their operational state until an administrator reviews them.
    op.execute("UPDATE ambulances SET verification_status = 'Submitted' WHERE verification_status IS NULL")
    op.execute("UPDATE ambulances SET equipment = '[]' WHERE equipment IS NULL")
    op.alter_column("ambulances", "verification_status", nullable=False)
    op.alter_column("ambulances", "equipment", nullable=False)
    op.create_check_constraint("ambulance_positive_capacity", "ambulances", "patient_capacity > 0")
    op.create_check_constraint("capacity_beds_within_total", "capacities", "occupied + reserved + out_of_service <= total")
    op.add_column("reservations", sa.Column("quantity", sa.Integer(), nullable=True))
    op.execute("UPDATE reservations SET quantity = 1 WHERE quantity IS NULL")
    op.alter_column("reservations", "quantity", nullable=False)
    op.create_check_constraint("reservation_positive_quantity", "reservations", "quantity > 0")
    op.create_table("responder_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False, unique=True),
        sa.Column("license_ref", sa.String(255), nullable=False),
        sa.Column("certifications", sa.JSON(), nullable=False),
        sa.Column("document_ref", sa.String(255), nullable=False),
        sa.Column("verification_status", sa.String(24), nullable=False),
    )
    op.create_index("ix_responder_profiles_user_id", "responder_profiles", ["user_id"])
    op.create_table("responder_shifts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responder_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("ambulance_id", sa.String(36), sa.ForeignKey("ambulances.id"), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_responder_shifts_responder_id", "responder_shifts", ["responder_id"])
    op.create_index("ix_responder_shifts_ambulance_id", "responder_shifts", ["ambulance_id"])
    op.create_index("one_active_responder_shift", "responder_shifts", ["responder_id"], unique=True, postgresql_where=sa.text("ended_at IS NULL"))
    op.create_index("one_active_vehicle_shift", "responder_shifts", ["ambulance_id"], unique=True, postgresql_where=sa.text("ended_at IS NULL"))


def downgrade():
    op.drop_table("responder_shifts")
    op.drop_table("responder_profiles")
    op.drop_constraint("reservation_positive_quantity", "reservations", type_="check")
    op.drop_column("reservations", "quantity")
    op.drop_constraint("capacity_beds_within_total", "capacities", type_="check")
    op.drop_constraint("ambulance_positive_capacity", "ambulances", type_="check")
    op.drop_column("ambulances", "vehicle_document_ref")
    op.drop_column("ambulances", "operating_region")
    op.drop_column("ambulances", "equipment")
    op.drop_column("ambulances", "verification_status")
