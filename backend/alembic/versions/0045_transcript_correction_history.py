"""Retain earlier versions of corrected voice transcripts."""

import sqlalchemy as sa
from alembic import op

revision = "0045"
down_revision = "0044"


def upgrade():
    op.create_table(
        "transcript_corrections",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("transcript_id", sa.String(36), sa.ForeignKey("transcripts.id"), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("previous_text", sa.Text(), nullable=False),
        sa.Column("corrected_text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(16), nullable=False),
        sa.UniqueConstraint("transcript_id", "revision", name="transcript_correction_revision"),
        sa.CheckConstraint("revision > 0", name="transcript_correction_positive_revision"),
        sa.CheckConstraint("source IN ('review', 'submission')", name="transcript_correction_source"),
    )


def downgrade():
    op.drop_table("transcript_corrections")
