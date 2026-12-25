# TERA feature matrix

| Module | Implemented and locally verified | Remaining implementation or acceptance |
| --- | --- | --- |
| Public reporting and private tracking | Manual, SOS and voice intake, GPS confirmation, saved cases, tracking links, cancellation requests, meeting points, and case summaries. | Physical phone accessibility and GPS, operator acceptance of SOS and tracking recovery procedures. |
| Maps and routing | Google Satellite integration, satellite and street fallback, exact pin selection, route provider adapters, stale GPS display, and route estimates. | Restricted Google credentials, live imagery, routing accuracy and staging fleet evidence. |
| Authentication and permissions | Account verification, recovery, privileged MFA controls, dedicated responder sessions, and assigned-patient and facility access checks. | Complete cross-organization and independent privacy and security review. |
| Dispatch and telemetry | Verification, assignment, progress, reassignment, support requests, scoped alerts, and automatic WebSocket recovery with polling. | Staffed operational drills, approved escalation and replacement procedures, live position and routing checks. |
| Hospital referral and reservation | Independent patient referrals, bed reservations, expiry and handover, plus a two-ambulance and two-hospital Chrome drill. | Actual capacity, diversion and alternate-routing operations, hospital partner acceptance. |
| Voice and Saathi | Local Whisper recording and submission, transcript correction, safe-count confirmation, clinical publication controls, and offline guide. | Deployed speech provider, multilingual and noisy-audio field tests, external clinical and rights approval. |
| Optimization | Research analysis and operational dispatch recommendations based on fleet readiness, capabilities and available routing. | Validate dispatch ranking with staging fleet and provider data. |
| Notifications | Durable inbox, SMTP outbox, push opt-in, Expo ticket and receipt handling, and worker status. | APNs and FCM credentials, physical phone delivery, SMS, and escalation policies. |
| Administration and analytics | Pilot approval, staffed areas and shifts, resource management, audit and System views, analytics and reports. | Finish remaining organization operations, review administrative permissions and reporting on staging. |
| Native responder app | Expo app with mission progress, offline receipts, foreground GPS, opt-in background GPS, shifts, support, and inbox. Android and iOS bundle export locally. | Native binaries, physical-device acceptance, background GPS and push under lock-screen and reconnect conditions. |
| Infrastructure and testing | PostgreSQL migrations, durable workers, readiness and metrics, backup safeguards, isolated restore evidence, and local automated tests. | Deployed Compose startup and recovery, protected object storage, staging performance measurements and final acceptance. |

See [Implementation Progress](../IMPLEMENTATION_PROGRESS.md) and [Production Readiness](PRODUCTION_READINESS.md) for test results and outstanding checks.

## Role workflows and handoffs

| Role | First screen | Primary workflow and handoff | Failure and recovery checks |
| --- | --- | --- | --- |
| Citizen | Citizen workspace | Create a report with a confirmed location, save the tracking link, and review dispatch updates. | Voice correction and typed recovery, map fallback, retry-safe report submission, private tracking recovery, and complaint resolution. |
| Operator | Incident desk | Verify the report, select a ready crew, coordinate patient referrals, and close the case after mission and patient outcomes are recorded. | WebSocket outage polling, crew decline and reassignment, missing or stale GPS, diversion and expired referrals, and blocked premature closure. |
| Responder | Field missions | Review assignment and shift readiness, confirm progress, share location with consent, and hand over the patient or record an authorized disposition. | Offline progress receipts, lost connection, shift conflicts, off-service vehicles, and native delivery tests still required. |
| Hospital coordinator | Hospital network | Review facility-scoped referrals, reserve capacity, confirm arrivals, and record handover. | Rejected or expired reservations, alternate referrals, patient-specific queues, and staged facility acceptance still required. |
| Administrator | Incident desk with administration navigation | Configure staff, pilot areas and hospitals, maintain fleet service and readiness, supervise workers and backups, and resolve complaints. | Deny privileged actions to other roles, preserve active missions during maintenance, and detect failed backups. |
| Analyst | Insights | Review organization-scoped operational trends and open the read-only incident register for context. | Block administration pages, scope fleet and case data by organization, and validate staging reports against source data. |
