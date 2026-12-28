"""Track who owns an incident and who is expected to accept a handoff."""
from alembic import op
import sqlalchemy as sa

revision = "0064"
down_revision = "0063"
ACTION = "POST /api/v1/incidents/{id}/dispatch-ownership"


def upgrade():
    for name in ("dispatch_owner", "dispatch_transfer"):
        op.add_column("incidents", sa.Column(f"{name}_id", sa.String(36)))
        op.add_column("incidents", sa.Column(f"{name}_since", sa.DateTime(timezone=True)))
        op.create_foreign_key(f"incident_{name}_user", "incidents", "users", [f"{name}_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_incidents_dispatch_owner_id", "incidents", ["dispatch_owner_id"])
    connection = op.get_bind()
    connection.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": ACTION})
    connection.execute(sa.text("INSERT INTO role_permissions (role_id, action) VALUES ('operator', :action)"), {"action": ACTION})


def downgrade():
    connection = op.get_bind()
    for table in ("permission_overrides", "role_permissions", "permissions"):
        connection.execute(sa.text(f"DELETE FROM {table} WHERE action = :action"), {"action": ACTION})
    op.drop_index("ix_incidents_dispatch_owner_id", table_name="incidents")
    for name in ("dispatch_owner", "dispatch_transfer"):
        op.drop_constraint(f"incident_{name}_user", "incidents", type_="foreignkey")
        op.drop_column("incidents", f"{name}_since")
        op.drop_column("incidents", f"{name}_id")
