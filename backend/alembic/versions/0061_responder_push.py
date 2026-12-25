"""Store opted-in responder push registrations and delivery receipts."""

from alembic import op
import sqlalchemy as sa

revision = "0061"
down_revision = "0060"
ACTIONS = ("GET /api/v1/responder/notifications/device", "POST /api/v1/responder/notifications/device")


def upgrade():
    for action in ACTIONS:
        op.get_bind().execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
        op.get_bind().execute(sa.text(
            "INSERT INTO role_permissions (role_id, action) VALUES ('responder', :action)"
        ), {"action": action})
    op.create_table(
        "responder_push_registrations",
        sa.Column("responder_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("session_id", sa.String(36), sa.ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token", sa.String(255), unique=True, nullable=False),
    )
    op.add_column("responder_notification_outbox", sa.Column("provider_receipt_id", sa.String(128)))
    op.drop_constraint("responder_outbox_channel", "responder_notification_outbox", type_="check")
    op.create_check_constraint("responder_outbox_channel", "responder_notification_outbox", "channel IN ('email', 'push')")


def downgrade():
    for action in ACTIONS:
        op.get_bind().execute(sa.text("DELETE FROM role_permissions WHERE action = :action"), {"action": action})
        op.get_bind().execute(sa.text("DELETE FROM permissions WHERE action = :action"), {"action": action})
    op.execute("DELETE FROM responder_notification_outbox WHERE channel = 'push'")
    op.drop_constraint("responder_outbox_channel", "responder_notification_outbox", type_="check")
    op.create_check_constraint("responder_outbox_channel", "responder_notification_outbox", "channel = 'email'")
    op.drop_column("responder_notification_outbox", "provider_receipt_id")
    op.drop_table("responder_push_registrations")
