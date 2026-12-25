"""Store explicit dispatch messages for private citizen tracking."""

from alembic import op
import sqlalchemy as sa

revision = "0052"
down_revision = "0051"

ACTION = "POST /api/v1/incidents/{id}/tracking-updates"


def upgrade():
    op.create_table(
        "dispatch_tracking_updates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.UniqueConstraint("incident_id", "request_key", name="dispatch_tracking_update_request"),
    )
    bind = op.get_bind()
    bind.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": ACTION})
    bind.execute(
        sa.text("INSERT INTO role_permissions (role_id, action) VALUES ('operator', :action), ('admin', :action)"),
        {"action": ACTION},
    )


def downgrade():
    bind = op.get_bind()
    bind.execute(sa.text("DELETE FROM permission_overrides WHERE action = :action"), {"action": ACTION})
    bind.execute(sa.text("DELETE FROM role_permissions WHERE action = :action"), {"action": ACTION})
    bind.execute(sa.text("DELETE FROM permissions WHERE action = :action"), {"action": ACTION})
    op.drop_table("dispatch_tracking_updates")
