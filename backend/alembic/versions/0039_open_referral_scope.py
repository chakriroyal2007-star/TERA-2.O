"""Allow simultaneous open referrals for distinct registered patients."""

from alembic import op
import sqlalchemy as sa

revision = "0039"
down_revision = "0038"


def upgrade():
    op.create_index("one_open_patient_referral", "referrals", ["patient_id"], unique=True,
                    postgresql_where=sa.text("patient_id IS NOT NULL AND status IN ('pending','accepted','arrived')"))
    op.create_index("one_open_legacy_referral", "referrals", ["incident_id"], unique=True,
                    postgresql_where=sa.text("patient_id IS NULL AND status IN ('pending','accepted','arrived')"))
    op.drop_index("one_open_referral", table_name="referrals")


def downgrade():
    op.create_index("one_open_referral", "referrals", ["incident_id"], unique=True,
                    postgresql_where=sa.text("status != 'rejected'"))
    op.drop_index("one_open_patient_referral", table_name="referrals")
    op.drop_index("one_open_legacy_referral", table_name="referrals")
