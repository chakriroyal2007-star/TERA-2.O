"""Grant acknowledgement dashboard access to dispatch operators."""

from alembic import op
from sqlalchemy import text

revision = "0024"
down_revision = "0023"


ACTION = "GET /api/v1/operations/acknowledgements"


def upgrade():
    bind = op.get_bind()
    bind.execute(text("INSERT INTO permissions (action) VALUES (:action)"), {"action": ACTION})
    bind.execute(
        text("INSERT INTO role_permissions (role_id, action) VALUES ('operator', :action), ('admin', :action)"),
        {"action": ACTION},
    )


def downgrade():
    bind = op.get_bind()
    bind.execute(text("DELETE FROM permission_overrides WHERE action = :action"), {"action": ACTION})
    bind.execute(text("DELETE FROM role_permissions WHERE action = :action"), {"action": ACTION})
    bind.execute(text("DELETE FROM permissions WHERE action = :action"), {"action": ACTION})
