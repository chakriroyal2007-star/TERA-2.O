"""Track clinical review and publication of educational videos."""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"


def upgrade():
    op.create_table(
        "clinical_videos",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("slug", sa.String(100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("language", sa.String(8), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("youtube_id", sa.String(11), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("author_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("reviewer_id", sa.String(36), sa.ForeignKey("users.id")),
        sa.Column("reviewer_qualification", sa.String(200)),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("review_due_at", sa.DateTime(timezone=True)),
        sa.Column("approval_state", sa.String(12), nullable=False),
        sa.UniqueConstraint("slug", "language", "version", name="clinical_video_version_unique"),
        sa.CheckConstraint("version > 0", name="clinical_video_positive_version"),
        sa.CheckConstraint(
            "approval_state IN ('draft', 'approved', 'rejected', 'retired')",
            name="clinical_video_approval_state",
        ),
        sa.CheckConstraint(
            "approval_state != 'approved' OR (reviewer_id IS NOT NULL AND reviewer_id != author_id "
            "AND reviewer_qualification IS NOT NULL AND reviewed_at IS NOT NULL AND review_due_at > reviewed_at "
            "AND review_due_at IS NOT NULL)",
            name="clinical_video_approval_record",
        ),
    )


def downgrade():
    op.drop_table("clinical_videos")
