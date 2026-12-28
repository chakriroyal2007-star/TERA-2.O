"""Persist safety check-ins and road hazard reports."""
import sqlalchemy as sa
from alembic import op

revision = "0065"
down_revision = "0064"
branch_labels = None
depends_on = None

STAFF_ACTIONS = (
    "GET /api/v1/operations/hazards",
    "GET /api/v1/operations/hazards/{hazard_id}/photo",
    "POST /api/v1/operations/hazards/{hazard_id}",
)


def upgrade():
    for name, kind in (("entrance", sa.String(240)), ("entrance_latitude", sa.Float()), ("entrance_longitude", sa.Float())):
        op.add_column("reporter_meeting_locations", sa.Column(name, kind))

    op.create_table(
        "safety_check_ins",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("recipient", sa.String(254), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(24), nullable=False),
        sa.Column("latitude", sa.Float()),
        sa.Column("longitude", sa.Float()),
        sa.Column("location_at", sa.DateTime(timezone=True)),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt", sa.DateTime(timezone=True), nullable=False),
        sa.Column("shared_until", sa.DateTime(timezone=True)),
        sa.Column("reminder_at", sa.DateTime(timezone=True)),
        sa.Column("reminder_attempts", sa.Integer(), nullable=False),
        sa.UniqueConstraint("user_id", "request_key"),
    )
    op.create_index("ix_safety_check_ins_user_id", "safety_check_ins", ["user_id"])
    op.create_index("ix_safety_check_ins_due", "safety_check_ins", ["status", "next_attempt"])
    op.create_index("ix_safety_check_ins_reminder", "safety_check_ins", ["status", "reminder_at"])
    op.create_table(
        "road_hazards",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False, unique=True),
        sa.Column("category", sa.String(24), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("photo", sa.LargeBinary()),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="RESTRICT")),
        sa.Column("duplicate_of", sa.String(36), sa.ForeignKey("road_hazards.id", ondelete="RESTRICT")),
        sa.Column("history", sa.JSON(), nullable=False),
    )
    op.create_index("ix_road_hazards_organization_id", "road_hazards", ["organization_id"])
    op.create_index("ix_road_hazards_nearby", "road_hazards", ["category", "latitude", "longitude"])
    op.create_table(
        "dispatch_backup_alerts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("trigger", sa.String(36), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("next_attempt", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("incident_id", "trigger"),
    )
    op.create_index("ix_dispatch_backup_alert_due", "dispatch_backup_alerts", ["status", "next_attempt"])
    for action in STAFF_ACTIONS:
        op.get_bind().execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
        op.get_bind().execute(sa.text("INSERT INTO role_permissions (role_id, action) VALUES ('operator', :action)"), {"action": action})


def downgrade():
    for table in ("permission_overrides", "role_permissions", "permissions"):
        for action in STAFF_ACTIONS:
            op.get_bind().execute(sa.text(f"DELETE FROM {table} WHERE action = :action"), {"action": action})
    for name in ("entrance_longitude", "entrance_latitude", "entrance"):
        op.drop_column("reporter_meeting_locations", name)
    op.drop_table("dispatch_backup_alerts")
    op.drop_table("road_hazards")
    op.drop_table("safety_check_ins")
