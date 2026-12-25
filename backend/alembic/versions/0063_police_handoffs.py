"""Store police handoffs and grant scoped dispatch access."""
from alembic import op
import sqlalchemy as sa

revision = "0063"
down_revision = "0062"
ACTIONS = tuple(f"{method} /api/v1/incidents/{{id}}/police-handoff" for method in ("GET", "POST"))


def upgrade():
    op.create_table(
        "police_handoffs",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"),
                  unique=True, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("acknowledgement_id", sa.String(160)),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
    )
    connection = op.get_bind()
    for action in ACTIONS:
        connection.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
        connection.execute(sa.text(
            "INSERT INTO role_permissions (role_id, action) VALUES ('operator', :action)"
        ), {"action": action})


def downgrade():
    connection = op.get_bind()
    for table in ("permission_overrides", "role_permissions", "permissions"):
        for action in ACTIONS:
            connection.execute(sa.text(f"DELETE FROM {table} WHERE action = :action"), {"action": action})
    op.drop_table("police_handoffs")
