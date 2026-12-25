"""Allocate new case IDs with a PostgreSQL sequence."""

from alembic import op

revision = "0030"
down_revision = "0029"


def upgrade():
    op.execute("CREATE SEQUENCE incident_case_number START WITH 1000000")
    op.execute("""
        SELECT setval('incident_case_number', GREATEST(999999,
            COALESCE(MAX(substring(case_id from '^TERA-[0-9]{4}-([0-9]{1,18})$')::bigint), 0)))
        FROM incidents
    """)


def downgrade():
    op.execute("DROP SEQUENCE incident_case_number")
