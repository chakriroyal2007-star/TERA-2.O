"""Register the supervisor's non-transport outcome correction permission."""

from alembic import op
import sqlalchemy as sa

revision = "0043"
down_revision = "0042"
ACTION = "POST /api/v1/incidents/{id}/patients/{patient_id}/no-transport/correct"


def upgrade():
    op.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)").bindparams(action=ACTION))


def downgrade():
    op.execute(sa.text("DELETE FROM permissions WHERE action = :action").bindparams(action=ACTION))
