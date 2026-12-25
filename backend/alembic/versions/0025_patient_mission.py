"""Link registered patients to their transport mission."""

from alembic import op
import sqlalchemy as sa

revision = "0025"
down_revision = "0024"


def upgrade():
    op.add_column("patients", sa.Column("mission_id", sa.String(36), nullable=True))
    op.create_foreign_key("fk_patients_mission_id", "patients", "missions", ["mission_id"], ["id"])
    op.create_index("ix_patients_mission_id", "patients", ["mission_id"])


def downgrade():
    op.drop_index("ix_patients_mission_id", table_name="patients")
    op.drop_constraint("fk_patients_mission_id", "patients", type_="foreignkey")
    op.drop_column("patients", "mission_id")
