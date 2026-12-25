"""Record responder requests and dispatch decisions on active missions."""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"

ACTIONS = {
    "GET /api/v1/dispatch/mission-support": ("operator",),
    "GET /api/v1/missions/{id}/support": ("responder", "operator"),
    "POST /api/v1/missions/{id}/support": ("responder",),
    "POST /api/v1/missions/{id}/support/{support_id}/review": ("operator",),
}


def upgrade():
    op.create_table(
        "mission_support_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mission_id", sa.String(36), sa.ForeignKey("missions.id"), nullable=False),
        sa.Column("responder_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("client_request_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("details", sa.Text(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("acknowledged_by", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        sa.Column("resolved_by", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("resolution", sa.Text()),
        sa.UniqueConstraint("mission_id", "client_request_id", name="mission_support_client_id"),
        sa.CheckConstraint("kind IN ('backup', 'delay', 'breakdown')", name="mission_support_kind"),
        sa.CheckConstraint("status IN ('pending', 'acknowledged', 'resolved')", name="mission_support_status"),
    )
    op.create_index("mission_support_history", "mission_support_requests", ["mission_id", "created_at"])
    op.create_index("one_open_support_per_kind", "mission_support_requests", ["mission_id", "kind"],
                    unique=True, postgresql_where=sa.text("status != 'resolved'"))
    for action, allowed in ACTIONS.items():
        op.get_bind().execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
        for role in allowed:
            op.get_bind().execute(sa.text(
                "INSERT INTO role_permissions (role_id, action) VALUES (:role, :action)"
            ), {"role": role, "action": action})


def downgrade():
    for action in ACTIONS:
        op.get_bind().execute(sa.text("DELETE FROM role_permissions WHERE action = :action"), {"action": action})
        op.get_bind().execute(sa.text("DELETE FROM permissions WHERE action = :action"), {"action": action})
    op.drop_table("mission_support_requests")
