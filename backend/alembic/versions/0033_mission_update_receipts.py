"""Persist acknowledgement receipts for offline responder progress updates."""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"


def upgrade():
    op.create_table(
        "mission_update_receipts",
        sa.Column("mission_id", sa.String(36), sa.ForeignKey("missions.id"), primary_key=True),
        sa.Column("client_update_id", sa.String(36), primary_key=True),
        sa.Column("responder_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("expected_status", sa.String(24), nullable=False),
        sa.Column("applied_status", sa.String(24), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("mission_update_receipts")
