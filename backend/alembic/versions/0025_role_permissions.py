"""Grant the hospital and responder workflow actions.

Revision ID: 0025
Revises: 0024
"""
from alembic import op
import sqlalchemy as sa

revision = "0025"
down_revision = "0024"


def upgrade():
    access = {
        "admin": [
            "POST /api/v1/admin/ambulances/{id}/verify",
            "POST /api/v1/admin/responders/{id}/verify",
        ],
        "responder": [
            "GET /api/v1/responder/profile",
            "POST /api/v1/responder/profile",
            "GET /api/v1/responder/vehicles",
            "POST /api/v1/responder/shift/start",
            "POST /api/v1/responder/shift/end",
        ],
    }
    for role, actions in access.items():
        for action in actions:
            op.execute(sa.text("INSERT INTO permissions (action) VALUES (:action) ON CONFLICT DO NOTHING").bindparams(action=action))
            op.execute(sa.text("INSERT INTO role_permissions (role_id, action) VALUES (:role, :action) ON CONFLICT DO NOTHING").bindparams(role=role, action=action))


def downgrade():
    for action in (
        "POST /api/v1/admin/ambulances/{id}/verify", "POST /api/v1/admin/responders/{id}/verify",
        "GET /api/v1/responder/profile", "POST /api/v1/responder/profile", "GET /api/v1/responder/vehicles",
        "POST /api/v1/responder/shift/start", "POST /api/v1/responder/shift/end",
    ):
        op.execute(sa.text("DELETE FROM role_permissions WHERE action = :action").bindparams(action=action))
        op.execute(sa.text("DELETE FROM permissions WHERE action = :action").bindparams(action=action))
