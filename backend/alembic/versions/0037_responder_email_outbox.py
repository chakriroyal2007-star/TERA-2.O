"""Store durable responder notification delivery attempts."""

from alembic import op
import sqlalchemy as sa

revision = "0037"
down_revision = "0036"


def upgrade():
    op.create_table(
        "responder_notification_outbox",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("notification_id", sa.String(36), sa.ForeignKey("responder_notifications.id"), nullable=False),
        sa.Column("channel", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("claim_token", sa.String(36)),
        sa.Column("claimed_until", sa.DateTime(timezone=True)),
        sa.Column("submitted_at", sa.DateTime(timezone=True)),
        sa.Column("last_result", sa.String(64)),
        sa.UniqueConstraint("notification_id", "channel", name="responder_outbox_once_per_channel"),
        sa.CheckConstraint("channel IN ('email')", name="responder_outbox_channel"),
        sa.CheckConstraint(
            "status IN ('queued', 'processing', 'retrying', 'submitted', 'failed', 'skipped')",
            name="responder_outbox_status",
        ),
    )
    op.create_index("responder_outbox_ready", "responder_notification_outbox",
                    ["channel", "status", "available_at", "claimed_until"])


def downgrade():
    op.drop_table("responder_notification_outbox")
