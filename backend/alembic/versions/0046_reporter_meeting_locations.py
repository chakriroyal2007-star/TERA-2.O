"""Store private reporter meeting locations independently of incident pins."""

import sqlalchemy as sa
from alembic import op

revision = "0046"
down_revision = "0045"


def upgrade():
    op.create_table(
        "reporter_meeting_locations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("incident_id", sa.String(36), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("request_key", sa.String(36), nullable=False),
        sa.Column("landmark", sa.String(240), nullable=False),
        sa.Column("latitude", sa.Float()),
        sa.Column("longitude", sa.Float()),
        sa.UniqueConstraint("incident_id", "request_key", name="reporter_meeting_location_request"),
    )


def downgrade():
    op.drop_table("reporter_meeting_locations")
