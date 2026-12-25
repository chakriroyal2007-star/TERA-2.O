"""Add renewal, cancellation, and expiry for hospital reservations."""

from alembic import op
import sqlalchemy as sa

revision = "0040"
down_revision = "0039"

ACTIONS = ("POST /api/v1/referrals/{id}/reservation/renew", "POST /api/v1/referrals/{id}/reservation/cancel")


def upgrade():
    op.add_column("reservations", sa.Column("expires_at", sa.DateTime(timezone=True)))
    op.add_column("reservations", sa.Column("released_at", sa.DateTime(timezone=True)))
    op.drop_constraint("reservations_status_check", "reservations", type_="check")
    op.create_check_constraint("reservations_status_check", "reservations",
                               "status IN ('reserved','occupied','expired','cancelled')")
    op.drop_constraint("referrals_status_check", "referrals", type_="check")
    op.create_check_constraint("referrals_status_check", "referrals",
                               "status IN ('pending','accepted','rejected','arrived','handed_over','expired','cancelled')")
    op.create_index("hospital_reservations_due", "reservations", ["expires_at"],
                    postgresql_where=sa.text("status = 'reserved' AND expires_at IS NOT NULL"))
    for action in ACTIONS:
        op.execute(sa.text("INSERT INTO permissions (action) VALUES (:action)").bindparams(action=action))
        op.execute(sa.text("INSERT INTO role_permissions (role_id, action) VALUES ('hospital', :action)").bindparams(action=action))


def downgrade():
    # The former statuses cannot represent released reservations.
    op.drop_constraint("referrals_status_check", "referrals", type_="check")
    op.create_check_constraint("referrals_status_check", "referrals",
                               "status IN ('pending','accepted','rejected','arrived','handed_over')")
    op.drop_constraint("reservations_status_check", "reservations", type_="check")
    op.create_check_constraint("reservations_status_check", "reservations", "status IN ('reserved','occupied')")
    op.drop_index("hospital_reservations_due", table_name="reservations")
    op.drop_column("reservations", "released_at")
    op.drop_column("reservations", "expires_at")
    for action in ACTIONS:
        op.execute(sa.text("DELETE FROM role_permissions WHERE action = :action").bindparams(action=action))
        op.execute(sa.text("DELETE FROM permissions WHERE action = :action").bindparams(action=action))
