"""Require documented organization approval for public pilot coverage."""

from alembic import op
import sqlalchemy as sa

revision = "0059"
down_revision = "0058"


def upgrade():
    op.add_column("pilot_service_areas", sa.Column("approval_revision", sa.Integer(), server_default="1", nullable=False))
    op.create_table(
        "pilot_operating_approvals",
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("approved_revision", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("policy_reference", sa.String(200), nullable=False),
        sa.Column("readiness_note", sa.String(500), nullable=False),
        sa.Column("escalation_contact", sa.String(200), nullable=False),
        sa.Column("fallback_procedure", sa.String(500), nullable=False),
        sa.Column("suspension_reason", sa.String(500)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("pilot_operating_approvals")
    op.drop_column("pilot_service_areas", "approval_revision")
