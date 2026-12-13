"""Allow administrators to assign an existing hospital coordinator.

Revision ID: 0026
Revises: 0025
"""
from alembic import op

revision = "0026"
down_revision = "0025"


def upgrade():
    op.execute("INSERT INTO permissions (action) VALUES ('PATCH /api/v1/admin/users/{id}/hospital') ON CONFLICT DO NOTHING")
    op.execute("INSERT INTO role_permissions (role_id, action) VALUES ('admin', 'PATCH /api/v1/admin/users/{id}/hospital') ON CONFLICT DO NOTHING")


def downgrade():
    op.execute("DELETE FROM role_permissions WHERE action = 'PATCH /api/v1/admin/users/{id}/hospital'")
    op.execute("DELETE FROM permissions WHERE action = 'PATCH /api/v1/admin/users/{id}/hospital'")
