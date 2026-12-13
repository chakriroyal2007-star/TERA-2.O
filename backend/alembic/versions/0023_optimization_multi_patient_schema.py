"""Optimization multi patient schema, capacity, and index updates.

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-18
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0023'
down_revision = '0022'


def upgrade():
    # 1. Add capacity, equipment and live coordinates to ambulances
    op.execute(sa.text("ALTER TABLE ambulances ADD COLUMN IF NOT EXISTS patient_capacity INTEGER NOT NULL DEFAULT 2"))
    op.execute(sa.text("ALTER TABLE ambulances ADD COLUMN IF NOT EXISTS equipment_level VARCHAR(50) DEFAULT 'ALS'"))
    op.execute(sa.text("ALTER TABLE ambulances ADD COLUMN IF NOT EXISTS current_latitude FLOAT"))
    op.execute(sa.text("ALTER TABLE ambulances ADD COLUMN IF NOT EXISTS current_longitude FLOAT"))
    op.execute(sa.text("ALTER TABLE ambulances ADD COLUMN IF NOT EXISTS current_speed FLOAT"))

    # 2. Add priority_score and priority_breakdown to incidents
    op.execute(sa.text("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS priority_score FLOAT"))
    op.execute(sa.text("ALTER TABLE incidents ADD COLUMN IF NOT EXISTS priority_breakdown JSON"))

    # 3. Create optimization_executions table
    op.execute(sa.text("""
        CREATE TABLE IF NOT EXISTS optimization_executions (
            id VARCHAR(36) PRIMARY KEY,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            algorithm VARCHAR(64) NOT NULL,
            status VARCHAR(32) DEFAULT 'completed' NOT NULL,
            input_summary JSON,
            output_summary JSON,
            execution_time_ms FLOAT DEFAULT 0.0 NOT NULL,
            created_by_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL
        )
    """))
    op.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_opt_exec_created_at ON optimization_executions (created_at)"))

    # 4. Drop unique constraint uq_active_mission_per_incident if present to allow multi-ambulance dispatch
    op.execute(sa.text("DROP INDEX IF EXISTS uq_active_mission_per_incident"))

    # 5. Register permissions for optimization endpoints
    opt_actions = [
        "GET /api/v1/optimization/priority-ranking",
        "GET /api/v1/optimization/weights",
        "PATCH /api/v1/optimization/weights",
        "POST /api/v1/optimization/allocate-ambulances",
        "GET /api/v1/optimization/hospital-ranking/{incident_id}",
        "POST /api/v1/optimization/dijkstra-route",
        "GET /api/v1/optimization/baseline-vs-optimized",
        "POST /api/v1/optimization/demo-simulation/load",
        "POST /api/v1/optimization/demo-simulation/reset",
    ]
    for action in opt_actions:
        op.execute(sa.text(f"INSERT INTO permissions (action) VALUES ('{action}') ON CONFLICT DO NOTHING"))

    for role in ["operator", "admin", "analyst", "responder", "hospital"]:
        for action in opt_actions:
            op.execute(sa.text(f"INSERT INTO role_permissions (role_id, action) VALUES ('{role}', '{action}') ON CONFLICT DO NOTHING"))

    extra_perms = [
        ("responder", "GET /api/v1/missions/{id}"),
        ("responder", "POST /api/v1/referrals/{id}/arrival"),
        ("responder", "POST /api/v1/referrals/{id}/handover"),
        ("operator", "POST /api/v1/referrals/{id}/arrival"),
        ("operator", "POST /api/v1/referrals/{id}/handover"),
    ]
    for role, act in extra_perms:
        op.execute(sa.text(f"INSERT INTO permissions (action) VALUES ('{act}') ON CONFLICT DO NOTHING"))
        op.execute(sa.text(f"INSERT INTO role_permissions (role_id, action) VALUES ('{role}', '{act}') ON CONFLICT DO NOTHING"))


def downgrade():
    try:
        op.drop_table("optimization_executions")
    except Exception:
        pass

    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_column("priority_breakdown")
        batch_op.drop_column("priority_score")

    with op.batch_alter_table("ambulances") as batch_op:
        batch_op.drop_column("current_speed")
        batch_op.drop_column("current_longitude")
        batch_op.drop_column("current_latitude")
        batch_op.drop_column("equipment_level")
        batch_op.drop_column("patient_capacity")
