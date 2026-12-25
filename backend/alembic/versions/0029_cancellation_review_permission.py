"""Grant dispatch operators permission to review cancellation requests."""

from alembic import op
from sqlalchemy import text

revision = "0029"
down_revision = "0028"
ACTION = "POST /api/v1/incidents/{id}/cancellation-review"


def upgrade():
    bind = op.get_bind()
    bind.execute(text("INSERT INTO permissions (action) VALUES (:action)"), {"action": ACTION})
    bind.execute(text("INSERT INTO role_permissions (role_id, action) VALUES ('operator', :action)"), {"action": ACTION})


def downgrade():
    bind = op.get_bind()
    bind.execute(text("DELETE FROM permission_overrides WHERE action = :action"), {"action": ACTION})
    bind.execute(text("DELETE FROM role_permissions WHERE action = :action"), {"action": ACTION})
    bind.execute(text("DELETE FROM permissions WHERE action = :action"), {"action": ACTION})
