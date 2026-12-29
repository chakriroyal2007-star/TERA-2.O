"""Keep TERA's direct PostgreSQL tables outside the Supabase Data API."""

from alembic import op

revision = "0067"
down_revision = "0066"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        DO $migration$
        DECLARE
            object_record record;
        BEGIN
            IF to_regnamespace('auth') IS NULL
                OR to_regnamespace('storage') IS NULL
                OR to_regrole('anon') IS NULL
                OR to_regrole('authenticated') IS NULL
                OR to_regrole('service_role') IS NULL THEN
                RETURN;
            END IF;

            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON TABLES
                FROM PUBLIC, anon, authenticated, service_role;
            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON SEQUENCES
                FROM PUBLIC, anon, authenticated, service_role;
            ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS
                FROM anon, authenticated, service_role;

            FOR object_record IN
                SELECT c.relname, c.relkind
                FROM pg_class c
                WHERE c.relnamespace = 'public'::regnamespace
                    AND c.relowner = current_user::regrole
                    AND c.relkind IN ('r', 'p', 'v', 'm', 'f', 'S')
                    AND NOT EXISTS (
                        SELECT 1 FROM pg_depend d
                        WHERE d.classid = 'pg_class'::regclass
                            AND d.objid = c.oid AND d.deptype = 'e'
                    )
            LOOP
                EXECUTE format(
                    'REVOKE ALL ON %s public.%I FROM PUBLIC, anon, authenticated, service_role',
                    CASE WHEN object_record.relkind = 'S' THEN 'SEQUENCE' ELSE 'TABLE' END,
                    object_record.relname
                );
            END LOOP;

            FOR object_record IN
                SELECT p.proname, pg_get_function_identity_arguments(p.oid) AS args
                FROM pg_proc p
                WHERE p.pronamespace = 'public'::regnamespace
                    AND p.proowner = current_user::regrole AND p.prokind IN ('f', 'p')
                    AND NOT EXISTS (
                        SELECT 1 FROM pg_depend d
                        WHERE d.classid = 'pg_proc'::regclass
                            AND d.objid = p.oid AND d.deptype = 'e'
                    )
            LOOP
                EXECUTE format(
                    'REVOKE ALL ON ROUTINE public.%I(%s) FROM PUBLIC, anon, authenticated, service_role',
                    object_record.proname, object_record.args
                );
            END LOOP;
        END
        $migration$;
    """)


def downgrade():
    # Never restore external access to report and identity data.
    pass
