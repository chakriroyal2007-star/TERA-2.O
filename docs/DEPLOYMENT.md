# TERA deployment and rollback

Use the isolated Compose setup in the [README](../README.md) for development. CI uses synthetic PostgreSQL and Redis fixtures. Use a distinct PostgreSQL database, Redis instance, evidence bucket, secrets and hostname for staging. Keep demo accounts and credentials in the synthetic environment.

1. Record the Git revision, current Alembic head, backup timestamp and intended intake mode. Back up PostgreSQL and private evidence separately and rehearse recovery in isolation.
2. Apply `alembic upgrade head` in staging using a dedicated migration connection. This change adds no migration and was verified with head `0067`.
3. Deploy the API and web client with the same release, HTTPS and secure cookies. Run the coordination worker continuously for staffed operation. Set server secrets through the deployment's secret store, using [.env.example](../.env.example) as the configuration reference.
4. Check JSON on `/api/v1/health`, `/api/v1/ready` and `/api/v1/public/intake-status`. Verify the operator, responder and hospital workflows with synthetic staging cases. Include lost connectivity, restore and alternate-hospital drills.
5. Record the staging checks in the [readiness tracker](PRODUCTION_READINESS.md) before enabling a supervised pilot on the intended deployment.

If release checks fail, suspend new pilot intake and use the partner's phone or radio fallback for active cases. Roll back the web, API and workers together to the last verified compatible revision. Confirm schema compatibility first. For a database recovery, restore into an empty target, reconcile accepted cases with the operating desk, restore private evidence and validate sample records before reconnecting the application. The [readiness tracker](PRODUCTION_READINESS.md) records the native recovery commands, and the [pilot plan](PILOT_PLAN.md) covers operational handoffs.

### Reports with a landmark and no confirmed pin

For staffed pilot intake, set `DISPATCH_INTAKE_BACKUP_EMAIL` only after the operating partner designates a central triage desk. The central desk must be able to review the partner intake queue and establish location and coverage. Use the host's server environment settings and an approved SMTP service with TLS. Only supported categories can enter this review path. A report awaiting location review has no verified coverage. If the mailbox is absent, pilot callers submitting without a pin receive the emergency fallback promptly.

The reservation worker sends overdue unclaimed location-review alerts to this mailbox. It can also use the mailbox for covered cases without a unique configured backup. Organization-specific backups can receive overdue alerts for cases their organization already owns after the primary desk goes offline. Email carries a case reference and a link to the staff workspace. During the drill, verify the backup desk takes human ownership and can use the independent phone or radio fallback.
