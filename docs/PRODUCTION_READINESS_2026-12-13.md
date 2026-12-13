# TERA production readiness audit — 13 December 2026

## Status

**Not ready for public emergency operations or a production backend deployment.** This is a repository and configuration audit, not a supervised field validation. The frontend build and nine component tests passed. Database-backed tests could not run because the configured local PostgreSQL server was unavailable in this environment. No physical-device GPS, telephone, hospital, or ambulance partner test was performed.

## Findings and changes in this pass

| Area | Finding | Action |
| --- | --- | --- |
| Vercel database | The serverless entry point and config could create or use ephemeral SQLite, losing emergency records. Production Vercel has no `DATABASE_URL` configured. | Removed serverless import-time table creation and seeding; require production mode and persistent external PostgreSQL. |
| Startup | Startup invoked `bootstrap_defaults`, which contains fixed-password privileged accounts and fabricated hospitals and ambulances. | Removed automatic startup bootstrap. Database migrations and explicit administrator setup are required. |
| Research simulation | Operator controls could seed fake incidents and animate vehicle positions as though live. | Removed those operator controls and map interpolation. Simulation API now returns 404 outside `TESTING=true`. |
| Operator map | Missing coordinates were replaced with fixed Tirupati positions. | Omit markers without recorded coordinates. |
| Responder GPS | Device geolocation and telemetry APIs exist, but browser background updates are not reliable on locked devices. | Physical-device and native/background tracking work remains. |
| Routing and OPTIMA | Road routing adapters exist, but some optimization paths still use fixed coordinates and speed-based ETA estimates. | Must be corrected before operational recommendations are trusted. |
| Clinical guidance | AI and static companion material exist. | Medical review and approval are still required. |
| Communications | Provider boundaries exist. | Configured calls, SMS, and end-to-end delivery require live provider tests. |

## Deployment gate

Configure `ENVIRONMENT=production`, `COOKIE_SECURE=true`, a unique `SECRET_KEY`, a persistent externally reachable PostgreSQL `DATABASE_URL`, private storage credentials, and required communication and routing providers. Run `alembic upgrade head` against that database before starting the API. Verify `/api/ready`, incident persistence after restart, role isolation, and a staffed end-to-end pilot. Do not direct the public to this service as an official emergency channel before authorisation and operational partnerships.

## Next implementation phases

1. Remove remaining fabricated coordinates, contacts, vehicle capabilities, and ETA calculations from optimization and responder views.
2. Complete verified hospital and responder onboarding with transactional capacity and mission assignment.
3. Validate GPS freshness, road routing, multi-patient allocation, and failover against a real PostgreSQL environment.
4. Configure and test communications, medical guidance approval, and supervised physical-device workflows.
