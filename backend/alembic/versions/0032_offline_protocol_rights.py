"""Record permission to distribute approved protocol text offline."""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"


def upgrade():
    op.add_column("emergency_protocol_versions", sa.Column("offline_rights_reference", sa.Text()))


def downgrade():
    op.drop_column("emergency_protocol_versions", "offline_rights_reference")
