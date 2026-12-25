"""Add renewable browser-session leases for staffed pilot dispatch desks."""

from alembic import op
import sqlalchemy as sa

revision = "0058"
down_revision = "0057"

ACTIONS = ("GET /api/v1/operations/desk-duty", "POST /api/v1/operations/desk-duty")


def upgrade():
    op.create_table(
        "operator_desk_duties",
        sa.Column("session_family_id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_operator_desk_duties_organization_id", "operator_desk_duties", ["organization_id"])
    bind = op.get_bind()
    for action in ACTIONS:
        bind.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)"), {"action": action})
        bind.execute(sa.text("INSERT INTO role_permissions (role_id, action) VALUES ('operator', :action)"), {"action": action})


def downgrade():
    bind = op.get_bind()
    for action in ACTIONS:
        bind.execute(sa.text("DELETE FROM permission_overrides WHERE action = :action"), {"action": action})
        bind.execute(sa.text("DELETE FROM role_permissions WHERE action = :action"), {"action": action})
        bind.execute(sa.text("DELETE FROM permissions WHERE action = :action"), {"action": action})
    op.drop_table("operator_desk_duties")
