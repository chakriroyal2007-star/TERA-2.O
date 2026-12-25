"""Record responder shifts, vehicle reservations, and readiness."""

from alembic import op
import sqlalchemy as sa

revision = "0034"
down_revision = "0033"

ACTIONS = (
    "GET /api/v1/responder/shift",
    "POST /api/v1/responder/shift/start",
    "POST /api/v1/responder/shift/readiness",
    "POST /api/v1/responder/shift/end",
)


def upgrade():
    op.create_table(
        "responder_shifts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responder_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("ambulance_id", sa.String(36), sa.ForeignKey("ambulances.id"), nullable=False),
        sa.Column("ready_at", sa.DateTime(timezone=True)),
        sa.Column("available", sa.Boolean(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("NOT available OR (ready_at IS NOT NULL AND ended_at IS NULL)",
                           name="responder_shift_ready_when_available"),
    )
    op.create_index("responder_shift_history", "responder_shifts", ["responder_id", "created_at"])
    for column in ("responder_id", "ambulance_id"):
        op.create_index(f"one_open_shift_{column}", "responder_shifts", [column], unique=True,
                        postgresql_where=sa.text("ended_at IS NULL"))
    for action in ACTIONS:
        op.get_bind().execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
        op.get_bind().execute(sa.text(
            "INSERT INTO role_permissions (role_id, action) VALUES ('responder', :action) ON CONFLICT DO NOTHING"
        ), {"action": action})


def downgrade():
    for action in ACTIONS:
        op.get_bind().execute(sa.text(
            "DELETE FROM role_permissions WHERE role_id = 'responder' AND action = :action"
        ), {"action": action})
        op.get_bind().execute(sa.text("DELETE FROM permissions WHERE action = :action"), {"action": action})
    op.drop_table("responder_shifts")
