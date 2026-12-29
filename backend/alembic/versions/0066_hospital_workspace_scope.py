"""Clear hospital workspace choices outside the staff member's organization."""

from alembic import op

revision = "0066"
down_revision = "0065"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        UPDATE users
        SET hospital_id = NULL
        WHERE hospital_id IS NOT NULL
          AND EXISTS (
              SELECT 1 FROM memberships
              WHERE memberships.user_id = users.id AND memberships.role_id = 'hospital'
          )
          AND NOT EXISTS (
              SELECT 1 FROM hospitals JOIN memberships
                ON memberships.organization_id = hospitals.organization_id
              WHERE memberships.user_id = users.id AND hospitals.id = users.hospital_id
          )
    """)


def downgrade():
    # Discarded workspace preferences cannot be restored.
    pass
