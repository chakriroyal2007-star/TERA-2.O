"""Allow explicit, revocable emergency contact sharing for a single case."""

from alembic import op
import sqlalchemy as sa

revision = "0055"
down_revision = "0054"


def upgrade():
    op.create_table(
        "incident_contact_shares",
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("contacts", sa.JSON(), nullable=False),
        sa.Column("shared_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade():
    op.drop_table("incident_contact_shares")
