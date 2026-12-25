"""Add a private service complaint queue and citizen history."""

from alembic import op
import sqlalchemy as sa

revision = "0062"
down_revision = "0061"
CITIZEN_ACTIONS = ("GET /api/v1/account/complaints", "POST /api/v1/account/complaints")
ACTIONS = (*CITIZEN_ACTIONS, "GET /api/v1/admin/complaints", "POST /api/v1/admin/complaints/{id}/review")


def upgrade():
    op.create_table(
        "service_complaints",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("citizen_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="SET NULL")),
        sa.Column("request_id", sa.String(36), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reply", sa.Text()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("citizen_id", "request_id", name="service_complaint_retry"),
        sa.CheckConstraint("status IN ('submitted', 'in_review', 'resolved')", name="service_complaint_status"),
    )
    op.create_index("service_complaint_queue", "service_complaints", ["status", "created_at"])
    op.create_index("service_complaint_citizen", "service_complaints", ["citizen_id", "created_at"])
    for action in ACTIONS:
        op.get_bind().execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
    for action in CITIZEN_ACTIONS:
        op.get_bind().execute(sa.text(
            "INSERT INTO role_permissions (role_id, action) VALUES ('citizen', :action)"
        ), {"action": action})


def downgrade():
    for action in ACTIONS:
        for table in ("permission_overrides", "role_permissions", "permissions"):
            op.get_bind().execute(sa.text(f"DELETE FROM {table} WHERE action = :action"), {"action": action})
    op.drop_table("service_complaints")
