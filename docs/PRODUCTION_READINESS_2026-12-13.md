# TERA production readiness — 13 December 2026

## Status

The hospital and field responder workflows are implemented and covered by local integration tests. TERA is **not ready for public emergency use or a production backend deployment**. The currently linked Vercel production project has no persistent `DATABASE_URL` or production environment configuration. No staffed hospital or ambulance partner, device GPS, phone/SMS delivery, clinical review, or failover exercise has been validated.

## Completed in this branch

- Hospital registration collects real facility, emergency entrance, department, bed, contact, and verification reference data. A coordinator can only operate an assigned hospital. Administrator review is required before a hospital appears as available.
- Hospital referral acceptance reserves the requested number of beds atomically. Arrival and handover update the reservation and occupancy; unavailable beds cannot be accepted.
- Ambulance and responder profiles require administrator approval. A verified responder must start an exclusive vehicle shift before production dispatch. Vehicle and responder double assignments are blocked.
- Mission progress requires accepted referral and hospital handover before completion. Simulation progress endpoints are limited to test mode. One-time and streamed GPS use explicit consent and reject stale or future-order updates.
- The operator and responder views remove several fabricated defaults. The local frontend build and component suite pass. The backend PostgreSQL suite is run separately and must pass before push.

## Remaining release gates

1. Provision an externally reachable persistent PostgreSQL service, storage, secure production cookies, and provider secrets. Set `ENVIRONMENT=production`, `COOKIE_SECURE=true`, and `DATABASE_URL`; run `alembic upgrade head` before deployment.
2. Remove remaining simulated coordinates, contacts, capabilities, and speed-based ETAs from all optimization paths. Validate road routing and GPS freshness against live devices.
3. Replace manual document references with secure uploads and a real organization verification procedure.
4. Validate calls, SMS, browser notifications, backup dispatch, medical content, and incident retention with approved partners.
5. Run a staffed end-to-end pilot, restart/persistence check, role access review, and outage exercise. Browser background GPS needs a supported device strategy.

Do not publish this as an official emergency service until these gates are met.
