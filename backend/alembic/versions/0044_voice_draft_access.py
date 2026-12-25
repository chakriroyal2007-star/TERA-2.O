"""Bind anonymous voice drafts to an expiring browser capability."""

from alembic import op
import sqlalchemy as sa

revision = "0044"
down_revision = "0043"


def upgrade():
    op.add_column("voice_recordings", sa.Column("draft_access_hash", sa.String(64)))
    op.add_column("voice_recordings", sa.Column("draft_access_expires_at", sa.DateTime(timezone=True)))


def downgrade():
    op.drop_column("voice_recordings", "draft_access_expires_at")
    op.drop_column("voice_recordings", "draft_access_hash")
