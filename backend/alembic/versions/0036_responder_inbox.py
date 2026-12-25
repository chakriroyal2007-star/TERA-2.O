"""Add durable private notifications for responder missions."""

from alembic import op
import sqlalchemy as sa

revision = "0036"
down_revision = "0035"

ACTIONS = ("GET /api/v1/responder/notifications", "POST /api/v1/responder/notifications/{id}/read")


def upgrade():
    op.create_table(
        "responder_notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responder_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("mission_id", sa.String(36), sa.ForeignKey("missions.id"), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("kind IN ('assignment', 'replacement_assignment', 'reassigned', 'cancelled')",
                           name="responder_notification_kind"),
        sa.UniqueConstraint("mission_id", "kind", name="responder_notification_mission_kind"),
    )
    op.create_index("responder_inbox_history", "responder_notifications", ["responder_id", "created_at", "id"])
    for action in ACTIONS:
        op.get_bind().execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
        op.get_bind().execute(sa.text(
            "INSERT INTO role_permissions (role_id, action) VALUES ('responder', :action)"
        ), {"action": action})

    op.execute(sa.text("""
        INSERT INTO responder_notifications (id, created_at, responder_id, mission_id, kind)
        SELECT gen_random_uuid()::text, COALESCE(dispatched_at, created_at), responder_id, id, 'assignment'
        FROM missions WHERE status = 'assigned'
    """))


def downgrade():
    for action in ACTIONS:
        op.get_bind().execute(sa.text("DELETE FROM role_permissions WHERE action = :action"), {"action": action})
        op.get_bind().execute(sa.text("DELETE FROM permissions WHERE action = :action"), {"action": action})
    op.drop_table("responder_notifications")
