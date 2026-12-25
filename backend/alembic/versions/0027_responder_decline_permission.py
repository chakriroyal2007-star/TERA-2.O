"""Permit a responder to decline their own unacknowledged assignment."""

from alembic import op
from sqlalchemy import text

revision = "0027"
down_revision = "0026"
ACTION = "POST /api/v1/missions/{id}/cancel"


def upgrade():
    op.get_bind().execute(text(
        "INSERT INTO role_permissions (role_id, action) VALUES ('responder', :action) ON CONFLICT DO NOTHING"
    ), {"action": ACTION})


def downgrade():
    op.get_bind().execute(text(
        "DELETE FROM role_permissions WHERE role_id = 'responder' AND action = :action"
    ), {"action": ACTION})
