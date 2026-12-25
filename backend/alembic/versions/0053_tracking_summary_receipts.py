"""Record fingerprints of issued citizen tracking summaries."""

from alembic import op
import sqlalchemy as sa

revision = "0053"
down_revision = "0052"


def upgrade():
    op.create_table(
        "tracking_summary_receipts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.UniqueConstraint("incident_id", "sha256", name="tracking_summary_fingerprint"),
    )


def downgrade():
    op.drop_table("tracking_summary_receipts")
