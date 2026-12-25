"""Record manual non-transport outcomes without simulating hospital handover."""

from alembic import op
import sqlalchemy as sa

revision = "0042"
down_revision = "0041"
ACTIONS = {
    "POST /api/v1/incidents/{id}/patients/{patient_id}/no-transport": ("operator",),
    "POST /api/v1/missions/{id}/complete-without-transport": ("operator", "responder"),
}


def upgrade():
    op.add_column("patients", sa.Column("non_transport_reason", sa.Text()))
    op.add_column("patients", sa.Column("non_transport_recorded_at", sa.DateTime(timezone=True)))
    op.add_column("patients", sa.Column("non_transport_recorded_by_id", sa.String(36), sa.ForeignKey("users.id")))
    for action, allowed in ACTIONS.items():
        op.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)").bindparams(action=action))
        for role in allowed:
            op.execute(sa.text("INSERT INTO role_permissions (role_id, action) VALUES (:role, :action)")
                       .bindparams(role=role, action=action))


def downgrade():
    for action in ACTIONS:
        op.execute(sa.text("DELETE FROM role_permissions WHERE action = :action").bindparams(action=action))
        op.execute(sa.text("DELETE FROM permissions WHERE action = :action").bindparams(action=action))
    op.drop_column("patients", "non_transport_recorded_by_id")
    op.drop_column("patients", "non_transport_recorded_at")
    op.drop_column("patients", "non_transport_reason")
