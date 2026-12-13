"""Store the verified emergency entrance separately from hospital centre.

Revision ID: 0027
Revises: 0026
"""
from alembic import op
import sqlalchemy as sa

revision = "0027"
down_revision = "0026"


def upgrade():
    op.add_column("hospitals", sa.Column("district", sa.String(100)))
    op.add_column("hospitals", sa.Column("emergency_entrance_latitude", sa.Float()))
    op.add_column("hospitals", sa.Column("emergency_entrance_longitude", sa.Float()))
    op.add_column("hospitals", sa.Column("verification_document_ref", sa.String(255)))
    op.add_column("hospitals", sa.Column("emergency_24h", sa.Boolean(), nullable=False, server_default=sa.text("false")))
    op.create_check_constraint("hospital_entrance_latitude_valid", "hospitals", "emergency_entrance_latitude BETWEEN -90 AND 90")
    op.create_check_constraint("hospital_entrance_longitude_valid", "hospitals", "emergency_entrance_longitude BETWEEN -180 AND 180")


def downgrade():
    op.drop_constraint("hospital_entrance_longitude_valid", "hospitals", type_="check")
    op.drop_constraint("hospital_entrance_latitude_valid", "hospitals", type_="check")
    op.drop_column("hospitals", "emergency_24h")
    op.drop_column("hospitals", "verification_document_ref")
    op.drop_column("hospitals", "emergency_entrance_longitude")
    op.drop_column("hospitals", "emergency_entrance_latitude")
    op.drop_column("hospitals", "district")
