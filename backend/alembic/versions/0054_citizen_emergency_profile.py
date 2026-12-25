"""Add an optional account-private citizen emergency profile."""

from alembic import op
import sqlalchemy as sa

revision = "0054"
down_revision = "0053"


def upgrade():
    op.create_table(
        "citizen_emergency_profiles",
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("contacts", sa.JSON(), nullable=False),
        sa.Column("health", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("citizen_emergency_profiles")
