"""Store confirmed hospital emergency entrance and ambulance access details."""

import sqlalchemy as sa
from alembic import op

revision = "0038"
down_revision = "0037"
ACTION = "PUT /api/v1/hospitals/{id}/emergency-access"


def upgrade():
    op.add_column("hospitals", sa.Column("entrance_latitude", sa.Float()))
    op.add_column("hospitals", sa.Column("entrance_longitude", sa.Float()))
    op.add_column("hospitals", sa.Column("ambulance_access_instructions", sa.Text()))
    op.add_column("hospitals", sa.Column("emergency_access_verified_at", sa.DateTime(timezone=True)))
    op.add_column("hospitals", sa.Column("emergency_access_verified_by", sa.String(36), sa.ForeignKey("users.id")))
    op.create_check_constraint("hospital_entrance_coordinate_pair", "hospitals",
                               "(entrance_latitude IS NULL) = (entrance_longitude IS NULL)")
    op.create_check_constraint("hospital_entrance_latitude_range", "hospitals", "entrance_latitude BETWEEN -90 AND 90")
    op.create_check_constraint("hospital_entrance_longitude_range", "hospitals", "entrance_longitude BETWEEN -180 AND 180")
    op.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)").bindparams(action=ACTION))
    op.execute(sa.text("INSERT INTO role_permissions (role_id, action) VALUES ('hospital', :action)").bindparams(action=ACTION))


def downgrade():
    op.execute(sa.text("DELETE FROM role_permissions WHERE action = :action").bindparams(action=ACTION))
    op.execute(sa.text("DELETE FROM permissions WHERE action = :action").bindparams(action=ACTION))
    for constraint in ("hospital_entrance_coordinate_pair", "hospital_entrance_latitude_range", "hospital_entrance_longitude_range"):
        op.drop_constraint(constraint, "hospitals", type_="check")
    for column in ("emergency_access_verified_by", "emergency_access_verified_at",
                   "ambulance_access_instructions", "entrance_longitude", "entrance_latitude"):
        op.drop_column("hospitals", column)
