# TERA production readiness

## 2027-01-02 dispatch and receipt safeguards

The public landing page prioritizes the emergency number and identifies report-only mode. A caller can voluntarily save a private Quick SOS reference and use it in a new browser session to recover an existing receipt, even with intake closed. TERA sends no new report during the lookup.

A staffed pilot can enable a central intake mailbox for overdue landmark-only reports in supported categories. A case owner can confirm the pin after checking the location with the caller or against a verified pickup point. The API checks the organization's current coverage before recording the location. Dispatch follow-up includes overdue verified medical and road-collision cases with no active crew assignment. Mail submission and a dashboard alert still require a human to take responsibility.

The [pilot acceptance record](PILOT_PLAN.md#5-release-acceptance-record) covers the remaining field evidence, operating approvals, provider delivery and recovery drills. Use the [deployment instructions](DEPLOYMENT.md#reports-with-a-landmark-and-no-confirmed-pin) to configure the optional mailbox after approval.

## 2027-01-01 delivery status

| Scope | Priority | Status | Evidence and pilot acceptance | Owner |
| --- | --- | --- | --- | --- |
| Public intake and Quick SOS receipts | High | Tested | PostgreSQL and Chrome exercise receipt recovery. Rehearse poor connectivity at the pilot site and confirm callers can use an independent fallback. | Platform lead |
| Operator, ambulance and hospital lifecycle | Critical | Tested | Chrome exercised both single- and two-crew handover against PostgreSQL. Obtain staffed end-to-end drill acceptance on the target deployment. | Dispatch, fleet and hospital leads |
| Live pilot dependencies | Critical | Requires External Approval | The public host reported healthy dependencies in report-only mode. Pilot activation needs a persistent coordination worker, staffed coverage, participating fleet and receiving hospitals. | Platform and operations leads |
| Real-time delivery and interoperability | High | Tested | Chrome delivered new incidents through WebSocket and recovered through polling. Verify server capacity, physical-device notification delivery and partner fallback. | Platform and communications leads |
| Offline citizen intake and rural channels | High | In Progress | Landmark and assisted reporting, tab-local receipt recovery and emergency phone links exist. Durable citizen drafts, safe delayed submission and approved SMS/IVR providers remain open. | Product and communications leads |
| Advanced coordination | High | In Progress | Duplicate review, multi-patient transport, support requests and capacity reservations have local coverage. Inter-hospital transfers, partner escalation, disaster command and verified community responder acceptance remain open. | Operations lead |
| Voice, routing and external notifications | High | Requires External Approval | Local fallbacks and test adapters exist. Production language support, route accuracy, delivery receipts and clinical content require provider and partner acceptance. | Clinical, fleet and communications leads |
| Privacy, security and fleet devices | Critical | Requires External Approval | Local authorization tests and native bundle exports exist. Verify privacy, clinical and security controls with independent reviewers and signed builds on real phones. | Privacy, security and fleet leads |
| Recovery and performance | High | Tested | The database-only drill verified 100 synthetic cases and migration `0067`. Stage evidence restore and measure production-equivalent intake, routing, notifications and concurrent WebSockets. | Platform lead |

See the [bug tracker](BUG_TRACKER.md), [test report](TEST_REPORT.md), [deployment guide](DEPLOYMENT.md), [security review](SECURITY_REVIEW.md) and [pilot plan](PILOT_PLAN.md).

## Public preview and path to a staffed pilot

TERA has no confirmed dispatch, ambulance, or receiving-hospital partners. The report-only mode saves reports without dispatching responders. Keep intake closed while storage, Redis, or the database is unavailable. The manual and Quick SOS forms allow drafting while intake is closed or its status cannot be confirmed. Submissions, voice recording and evidence uploads require an available intake status from `GET /api/v1/public/intake-status`. The pages display the emergency number.

| Readiness gap | Deployment acceptance |
| --- | --- |
| API signing and encryption key | Vercel rejected the development placeholder. After a read-only database probe confirmed there were no TERA identity or tracking tables, the production key was replaced in Vercel's secret store. Review session, tracking and MFA recovery before subsequent rotations. |
| PostgreSQL | The API runs in Mumbai and connects to Supabase over TLS. Use session-mode PostgreSQL for migrations. Migration `0067` removes Supabase Data API grants on application tables and revokes default grants for new application tables. The TERA backend connects directly to PostgreSQL. Verify the migration head, anonymous API denial, and backup path before opening submissions. |
| Redis and private media | Vercel has a dedicated Upstash for Redis resource and a private Supabase Storage bucket. The bucket passed authenticated writes and reads and denied an unauthenticated read. The API supports regional S3 endpoints and session credentials through server-only environment settings. Verify both dependencies from the deployed readiness endpoint. |
| Continuous operations | Run the reservation worker and any enabled notification worker outside request lifetimes. Verify a current worker heartbeat, missed acknowledgement alerts, desk shift coverage and the independent telephone or radio fallback. |
| Partner and field acceptance | Record the supported area, categories and hours with a staffed partner. Verify ambulance coverage and receiving hospitals. Rehearse the full synthetic workflow on the intended host and physical phones before accepting real reports. |

On the intended HTTPS platform, first verify `GET /api/v1/ready` and the admin System page. To accept and save reports before dispatch coverage exists, set `PUBLIC_EMERGENCY_INTAKE_ENABLED=true` with `PILOT_DISPATCH_ENFORCED=false`. This returns `report_only` only when PostgreSQL is migrated and shared Redis and private evidence storage are healthy. Receipts and tracking record that dispatch coverage is unavailable, and public callers cannot address reports directly to a hospital.

An approved dispatch pilot must deliberately set `PUBLIC_EMERGENCY_INTAKE_ENABLED=true` and `PILOT_DISPATCH_ENFORCED=true`. Pilot intake opens with successful readiness checks, a current reservation-worker heartbeat and an approved, staffed service area with a checked-in operator. Hosted preview deployments stay closed. Quick SOS can check an existing receipt while intake is closed if the original tracking code is active and the browser still holds the request key. Verify an accepted report inside coverage, a declined report outside coverage and receipt recovery after a disconnected submission.

The hosted workflow demo uses the separate `tera-workflow-demo` Vercel project with authentication on all URLs, its own Supabase database and private evidence bucket, and synthetic accounts. Demo intake runs only with the dedicated project and database settings. It exercises the manual report, dispatch, transport, handover and closure workflow with fictional cases. Hosted demo requests use polling and database-backed case state. Real dispatch, outbound alerts, server-side speech transcription and shared Redis are disabled in this environment.

## December 29 emergency workflow audit

**Decision: keep TERA in preview.** The primary public site served the landing and report pages over HTTPS. Its API health and readiness probes each timed out on a 24-second retry, even though the speech status endpoint responded. The older documented hostname returned HTML for API paths. These were read-only checks. The emergency drills ran against disposable local PostgreSQL and Redis with synthetic staff, facilities and patient information.

The source changes preserve unknown incident locations and assistance counts in the control room. Quick SOS can include a category and an explicitly confirmed incident pin. Voice and manual submissions wait for selected evidence, cap waiting time, and distinguish a saved report from confirmed dispatch. Hospital workspace choices and duplicate review respect organization access. The readiness endpoint checks the deployed migration, and Vercel requires hosted PostgreSQL and persistent object storage for media. Vercel function scratch storage is instance-local. The repository also requires a running coordination worker for reservation expiry and follow-up. [Vercel runtime documentation](https://vercel.com/docs/functions/runtimes)

The audit passed 238 backend tests and 16 frontend tests. Focused backend reruns covered the final duplicate-review and evidence changes. The production web build succeeded. Across the main Chrome run and focused runs, 60 distinct scenarios passed, including two local Whisper inputs, consent-based submission, single- and multi-crew handover, map fallback, and reconnecting staff and responder workflows. The native PostgreSQL recovery drill restored migration `0066`, cases, missions and referrals into an empty database and rejected a restore into a populated target. A production-mode loopback HTTPS smoke test verified secure staff cookies, retry-safe receipt, private tracking and a live reservation worker on the restored database. Podman's Linux VM was unavailable locally.

The first GitHub run stopped in dependency-audit setup and during Compose startup. The audit now launches the scanner in an isolated tool environment. The pinned MinIO images returned 404 on Docker Hub, so the disposable Compose drill uses verified public Silo image digests. For a fresh operational installation, specify approved images with `TERA_OBJECT_STORAGE_IMAGE` and `TERA_OBJECT_STORAGE_CLIENT_IMAGE`, or supply a managed private S3 endpoint. [Silo release and deployment documentation](https://silo.pgsty.com/download/)

The npm scan reported zero advisories for production frontend dependencies. The Python scan found a Pillow advisory in the pinned release. TERA restricts photo decoding to JPEG, PNG and WebP, and the evidence path performs image validation and conversion without the ImageMath operation covered by the advisory. The upstream fix is marked for Pillow 13.1.0, which had no published PyPI release during the audit. Keep the dependency check open until an approved fixed build is available and verified. [Pillow upstream advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9)

Before relying on TERA operationally, record the following on the intended deployment:

1. A healthy migrated database, shared Redis, protected receipt and attachment storage, a live reservation worker, and an approved alerting and recovery drill that restores both records and evidence.
2. A staffed desk and named ambulance and emergency department partners. Run timed drills for report receipt, missed acknowledgements, alternate hospitals, handover and independent phone or radio fallback.
3. Physical phone checks for microphone, GPS, reconnection and responder notifications. Measure load and recovery against the operating partner's agreed targets.
4. Operating, clinical and privacy approval, including review of the languages and emergency guidance made available to the public.

In India, direct callers who need immediate police, fire or medical help to **112**. [Ministry of Home Affairs ERSS](https://www.mha.gov.in/emergency-response-support-system-erss)

## Dispatch and handoff acceptance

Migration `0064` records the case owner and a pending handoff. Assign each desk a supervisor and agree on the ownership deadline, crew and hospital acknowledgement deadlines, and the phone or radio fallback. The open case stays with its current owner until the recipient accepts. The desk flags an unclaimed case, an overdue handoff, an unavailable owner, and unconfirmed police delivery. Supervisors can take over and staff can record the outcome of a fallback call. These warnings appear in the staff dashboard. Arrange desk coverage and an independent fallback channel for times when the dashboard is unavailable.

- 227 backend tests and nine frontend component tests passed. The web production build passed with a bundle-size advisory.
- All 55 Chrome scenarios passed across the broad run and focused reruns. The hospital portal timed out once in the broad run and passed in isolation. Both microphone scenarios hit existing login rate limits in the broad run and passed on clean fixtures. The Google fallback ran separately with a synthetic browser key. The drills included local Whisper transcription, a confirmed pin, automatic voice submission, dispatch handoff, a manually recorded synthetic police acknowledgement, offline crew acknowledgement and reconnection, simulated GPS movement, hospital reservation and handover, two independent crews and hospitals, and a limited family link with a saved-contact SMS draft.
- The built web application and production-mode API passed a loopback HTTPS check for readiness, secure staff cookies, retry-safe submission, private dispatch status, and secure WebSocket replay. Dispatch notifications now wake connected desks after the database commit. The workspace waits for a valid update before showing the stream as connected, and falls back to polling when the stream is interrupted. A separate database restore preserved migration `0064` and case ownership. The local certificate and accounts were for the drill.

Before opening a staffed pilot, record a pass on the intended HTTPS deployment for each row below. Use synthetic cases and partner-approved test numbers or endpoints during drills.

| Owner | Required field or staging evidence |
| --- | --- |
| Dispatch lead | Approved service area and hours, live desk check-in, replacement coverage, a timed missed-claim and shift-handoff drill, and a working phone or radio fallback. Enable `PILOT_DISPATCH_ENFORCED` for supervised operation. |
| Fleet lead | Physical-device recording and location permission checks, actual responder push receipt, screen lock and reconnection, real route ETA and scene arrival, GPS stopping at mission end, and a backup voice channel. |
| Hospital lead | Confirmed emergency access point, real capacity updates, a recorded acceptance, a declined or withdrawn referral with alternate routing, and patient-specific handover. |
| Agency and communications leads | Agreed police jurisdiction and emergency-control-room fallback, gateway or logged phone acknowledgement, and a family draft sent by an authorized test reporter to a consenting test recipient. Server-originated family SMS needs its own provider and consent controls. |
| Clinical and language leads | Reviewed case-specific guidance, translations and video rights for each pilot language, plus representative noise and accent recordings, transcript correction and a typed fallback drill. |
| Platform and privacy leads | Deploy the release to the intended HTTPS host, run the Compose worker and recovery checks there, validate role access and retention, and rehearse operational alerts and restoration with both the database and protected evidence. |

## Latest local acceptance

- Passed 219 backend tests against disposable PostgreSQL and Redis instances.
- Passed 54 distinct browser scenarios across the main suite and focused reruns. These included both hospital handover lifecycles, a simulated Google Maps outage, and two real local Whisper transcriptions from synthetic microphone recordings.
- Passed nine frontend component tests, the production web build, mobile type checking, and Android and iOS bundle exports.
- Restored the browser database into an empty PostgreSQL target and matched its migration and closed case references. A second restore into that populated target was refused. A failed dump preserved the previous successful archive and was visible in the backup status markers.
- Verified local production-mode TLS startup, secure operator session cookies, and incident access from the restored database. Verified all six role logins in a separate loopback preview with synthetic accounts.

The Compose drill is wired into CI. This host could verify the shell and configuration syntax and run the native acceptance checks. Podman failed to start its networking socket, so Compose execution and staging acceptance remain open.

## Staging and pilot acceptance

The automated Compose drill in `infrastructure/verify_compose.sh` creates a disposable stack with synthetic data. It exercises intake through Nginx, private MinIO read/write, worker heartbeats, Redis loss and recovery, and PostgreSQL restore. The browser workflow runs both the single-crew and two-crew handover scenarios. The Android and iOS export checks validate JavaScript bundles.

Record the deployed revision, environment, timestamp, measured result, and owner for each staging or pilot check. Keep approval and drill evidence with the operating partner.

| Gate | Evidence to capture |
| --- | --- |
| Staging rollout | Run the production images behind the intended HTTPS origin. Verify the public and staff workflows, migrations, readiness, Redis/worker recovery, private storage access under the deployment identity, and restricted routing and map credentials. |
| Load and recovery | Repeat intake and the responder-to-hospital lifecycle at the agreed concurrency. Capture acknowledgement success, persisted case IDs, latency percentiles, and provider limits. Restore PostgreSQL and evidence into an isolated target, verify sample reports and attachments, and record elapsed recovery time and data loss against the agreed targets. |
| Native responder | Install signed builds on a physical Android device and iPhone. Check permission denial and revocation, screen lock, offline acknowledgement and reconnection, GPS freshness and stop behavior, and delivery of an assignment notification. |
| Speech and Saathi | Review representative recordings in the pilot languages and conditions. Record correction and typed recovery results, approval of each protocol and translation, video rights, and any offline distribution permissions. |
| Partner operations | Verify staffed coverage, vehicle readiness, the receiving-hospital roster, alternate referral, fallback communications, and the supported incident categories. Record clinical, privacy, and operating approval before activating the supervised pilot. |

| Readiness level | Status |
| --- | --- |
| Software implementation | Partial. See the feature matrix and implementation checklist. |
| Local integration | Prior slices have targeted local evidence. Full TERA 3.0 acceptance is open. |
| Staging deployment | Unverified. |
| External integrations | Production account configuration and partner verification pending. |
| Supervised pilot | Requires a staffed partner, verified coverage, and signed drill results. |
| Public emergency operations | Requires operating authority, clinical and privacy review, and reliability acceptance. |

The local development entry point is documented in the [README](../README.md). Research mode requires a dedicated demo database. Production may not enable automated speech fixtures. Do not enable live dispatch or publish clinical content until the applicable approvals are recorded.

## Current change verification

- `npm --prefix frontend run build` passed. Vite reported a bundle-size advisory.
- `npm --prefix frontend test` passed 9 component tests.
- `python -m compileall -q backend/app` passed.
- FastAPI TestClient returned 404 for DBMS overview and simulation load in the default operational profile.
- The full mandatory acceptance matrix, native mobile tests, staging performance targets, and backup/restore drill have not been executed in this change.

## Closure regression verification

`pytest -q tests/test_pilot_workflow.py tests/test_workflow.py` passed 11 tests against isolated PostgreSQL and Redis. The new regression rejects both closure entry points while a registered patient is unresolved. The run reported dependency deprecation warnings and a SQLAlchemy warning about the existing patient/referral foreign-key cycle. Full multi-ambulance acceptance remains open.

## Full backend baseline and local interface checks

The complete pytest suite was run against isolated PostgreSQL and Redis. The initial run exposed five production-boot tests inheriting the suite's TESTING=true environment. The test setup now disables TESTING when validating individual production settings and includes a separate assertion that production rejects TESTING=true. The corrected run passed 145 tests. The frontend build and nine component tests passed, with a Vite bundle-size advisory. Chrome opened both reporting routes, and the 390 px report layout had no horizontal overflow. The restarted local API reported PostgreSQL and Redis healthy.

Screenshots: [desktop homepage](screenshots/tera-pilot-home.png) and [mobile report](screenshots/tera-mobile-report.png). These checks do not establish staging, native device, load, recovery, clinical, or operational acceptance.

## Pilot coverage verification

Six focused backend workflow tests and nine frontend component tests passed. The build succeeded with the existing bundle-size advisory. The coverage regression exercised migration 0026, operator denial, administrator activation, covered and outside pins, deactivation, and expired windows. The current coverage check reflects an administrator-entered schedule. Published coverage and actual response capacity require participating partner verification.

## Concurrent intake check

`pytest -q -s tests/test_intake_burst.py tests/test_pilot_workflow.py` passed 10 tests against isolated PostgreSQL and Redis. The burst scheduled 100 requests concurrently through an ASGI transport, using ten synthetic client addresses to retain the configured per-IP report limit. All 100 acknowledgements matched committed rows with distinct case numbers. The measured batch took 0.622 seconds with p95 at 0.617 seconds. The check includes local application and database work, including PDF generation to a temporary directory. It does not measure staging network latency or multi-worker deployment.

The complete backend suite after migration 0030 passed **150 tests** against isolated PostgreSQL and Redis in 41.09 seconds. The restarted local preview reported both services connected.

## Database recovery safeguards

The Compose backup writes a temporary private file, validates the custom archive with `pg_restore --list`, and publishes the file only after both commands succeed. Both script entry points now use that path. The restore validates the archive and uses a single PostgreSQL transaction with an empty-target guard and error-stop behavior. It uses the configured Compose database user and name. The legacy SQL restore entry point previously allowed destructive SQL and now rejects that format.

Before a recovery drill, provision a fresh isolated Compose database, stop the application's writers on that recovery target, and run `./infrastructure/restore.sh <archive.dump>`. Check records and reservations before starting the recovered application. This archive is database-only. Restore evidence objects and local recordings from their separately maintained storage backups and verify their references against the recovered database.

Shell syntax and command-stub checks passed for partial dump cleanup, permissions, archive validation, transaction flags, and target-guard failure propagation. The real native PostgreSQL recovery drill is recorded below. Compose and staging recovery remain unverified.

For a non-Compose PostgreSQL recovery drill, the same scripts support `TERA_RECOVERY_NATIVE=1`. Set `PGHOST`, `PGPORT`, `PGUSER`, and `PGDATABASE` explicitly and make matching PostgreSQL client tools available on PATH. Use a protected PostgreSQL password file or another approved authentication method. Set `PGDATABASE` to the source for backup and to a separately provisioned empty target for restore. Run the target with application writes stopped. The restore guard and transactional behavior apply in both modes.

Restore runs under the target database login and omits source object owners and PostgreSQL grants. Reapply deployment database-role grants during recovery before connecting operational services. Application roles and memberships stored in TERA tables are part of the archive.

### Native PostgreSQL recovery drill

PostgreSQL 16.16 native tools ran the repository backup and restore scripts against two newly provisioned isolated loopback databases. The custom archive was private (mode 0600). The restored incident identifier and address, reserved bed and reservation state, evidence reference and bytes restored separately, Alembic revision 0030, and case-number sequence all matched expectations. A second restore against the populated target failed with the empty-target guard. The restored rows remained intact. No preview or production database was used as a restore target.

Saathi's catalog and guided protocol retrieval gate content by version approval and review date, and translations require medical verification. New seed imports start as drafts. Environments with legacy seeds need a clinical reviewer to reconcile approval records before publication. Clinical acceptance also requires reviewing the independent chat, static guidance, and video paths.

Outside development, the citizen chat uses emergency update mode, and the source-guidance and preview-video routes withhold development material. Reviewed video publication and verification of older session records and provider paths remain open.

Migration 0031 adds a reviewed online video catalog. Authorized administrators can list and create drafts at `/api/v1/companion/video-reviews` and record a decision at `/api/v1/companion/video-reviews/{video_id}`. Review requires a different administrator, their recorded qualification, and a future review date for approval. The system records the qualification supplied by the reviewer. The operating organization still needs to verify reviewer credentials and assess each video, source, and language version. The public library links to reviewed videos online. Administrators can use Saathi video reviews at `/app/saathi-reviews`. The staff screen was exercised in headless Chrome with synthetic API responses, while database-backed tests verified the API rules separately. Licensed offline packages remain open.

The English Saathi offline guide ships as a standalone HTML download. Protocol administrators record the distribution rights reference and next review date with their approval under `/api/v1/companion/protocols/{id}/review`. Downloads require the latest approved version, a recorded reviewer, and a verified source. The download uses the device clock and cannot receive early withdrawals while disconnected. It expires within seven days or at the earliest included review deadline. Clinical reviewers must confirm the materials and distribution rights before an environment has a published guide.

Guided session detail checks the pinned version's current approval before replaying protocol steps. Historical records remain available in storage for operational review. An external voice agent audit remains necessary because its configured instructions and delivery behavior are outside the local test environment.

Saathi live callbacks default to off. Model speech credentials and Voice Agents workspace credentials are separate. An explicitly configured workspace and agent version do not establish provider readiness. The current integration does not claim a browser agent session or final call outcome. Staging must verify agent behavior and authenticated outcome delivery before live callbacks are enabled. The provider contract is documented in [Create outbound call](https://docs.sarvam.ai/voice-agents/api/instant-outbound/create) and [Instant outbound call webhook payload](https://docs.sarvam.ai/voice-agents/api/instant-outbound/webhook-payload).

The responder web portal retains one eligible pending update per responder and mission on the same browser. Accepted, travelling, and manually confirmed arrival transitions can use durable server receipts. Until sync, the portal shows the last confirmed server state. A queued arrival receives its server timestamp when applied, so dispatch timing measures may include connectivity delay. The Chrome verification simulated the connection signal and API responses. A cold start with no network, a native responder build, and real-device GPS and reconnection tests remain open.

The [React Native responder project](../mobile/README.md) is in `mobile/`. It uses responder-only, short-lived access tokens and the existing mission authorization and receipt checks. TypeScript and native JavaScript bundle checks do not establish installability or runtime behavior on devices. A device build needs the Android SDK or full Xcode, neither of which was available locally. Foreground GPS, secure queue recovery, background operation, and real connectivity transitions still require physical-device acceptance.

Responder shift enrollment begins when a responder starts their first shift. Enrolled responders need an open, ready, available shift with the selected vehicle for a new dispatch or reassignment. A vehicle reserved by another shift is unavailable for that assignment. Existing responders who have never started a shift can still be dispatched with an unreserved vehicle. Availability reflects the responder's explicit setting and cannot establish network connectivity. The operational ranking uses the same shift eligibility and identifies a confirmed shift responder when there is one. An unreserved vehicle with an eligible responder can appear with readiness unconfirmed. Manual dispatch rechecks eligibility. Real-device validation and staging review of fleet and shift data remain open.

Responders can report breakdowns or delays or request backup through mission support. Dispatch acknowledgements and resolution notes are stored and shown to the assigned responder. The web dispatch queue polls for requests and the responder can check the acknowledgement. It provides no delivery or response guarantee. Support requests are online actions. The system does not automatically change mission status or assign replacement resources when a request is submitted.

The responder assignment inbox stores private notices in PostgreSQL with the mission change and exposes them through the authenticated native and web inbox. Opening a notice has no effect on mission progress. The client polls while active, so this does not provide a background notification or promise timely delivery to a disconnected device. Push delivery and real-device acceptance remain open.

Responder email uses the opt-in `notifications` Compose profile and `RESPONDER_EMAIL_NOTIFICATIONS=true` on the API and worker. The default preview does not enqueue email. Production email requires SMTP TLS. Track queued, processing, retrying, accepted, and terminal failures in System health. SMTP server acceptance means submitted. It does not prove delivery to an inbox. Lease recovery and a stable Message-ID reduce duplicate sends, but SMTP can accept a message before the worker loses its connection or commits, so a retry can duplicate delivery. Only isolated fake transport and a localhost SMTP sink were exercised. This machine has no Docker CLI, so the Compose worker profile still needs staging verification.

A hospital coordinator can confirm an emergency entrance and ambulance access instructions in the hospital dashboard. Existing hospital coordinates remain the fallback when an entrance is absent. Only an accepted or arrived referral can offer directions on an active mission, and current patient-specific referrals determine its destinations. Confirmation records the coordinator's action. It does not establish that the coordinates match the physical entrance. Migration 0039 allows distinct patient referrals on one incident. Downgrading to the earlier incident-wide unique index can fail after those records have been created, so verify data compatibility before rollback.

New hospital reservations default to a 60-minute deadline through `HOSPITAL_RESERVATION_MINUTES`. Existing reservations without a deadline require explicit renewal before the system schedules expiry. The Compose reservation worker releases due reservations before arrival. Confirmed arrivals retain their reservations until handover. The API checks deadlines before arrival or transport even if the cleanup worker is unavailable. Repository tests exercise expiry in isolated PostgreSQL. The local preview does not run the Compose worker, and staging still needs to validate its operation and the hospital response to a transport whose reservation expires.

Capacity freshness is measured per department and bed category. The default window is 30 minutes and can be configured with `HOSPITAL_CAPACITY_FRESH_MINUTES`. Existing rows without per-category confirmation are marked unconfirmed. Newly recorded counts must satisfy occupied plus reserved plus out-of-service beds no greater than total. The migration uses a PostgreSQL constraint that applies to new writes while preserving existing rows for reconciliation. After checking historic totals, validate the constraint in staging. Dispatch shows recorded counts with freshness context and gives stale or unconfirmed beds no ranking credit. Hospital acceptance remains the authoritative decision.

The dispatch follow-up panel surfaces an overdue or released bed reservation even when the expiry worker has not yet updated the referral. It marks active patient transport and pending replacement requests. A replacement acceptance clears only the affected patient's follow-up. The panel is organization-scoped and requires periodic polling. No route is automatically reassigned and no external notification is sent by this alert.

Dispatch can document a field decision that a patient does not require transport once an assigned crew confirms it is on scene and any associated hospital referral is resolved. TERA records the actor, time, and reason. It does not make the field decision. Dispatch and the assigned responder can complete a mission without transport when all of its patients have that documented outcome. A mixed mission still requires hospital handover for each transported patient. An administrator can correct the displayed disposition while the mission remains on scene, with an audit record of the original decision and the correction. Completed missions are protected by the normal correction endpoint. Clinical governance, case review after mission completion, and device acceptance remain open.

The local voice rules distinguish explicit corrections from conflicting counts. A correction replaces the relevant spoken count while retaining other known facts. The form preserves an existing pin and its reviewed pickup address during re-extraction, and an explicit zero survives manual submission. Synthetic audio fixtures and a browser test cover the local behavior. Live speech recognition accuracy and multilingual correction phrasing still require staging validation with representative recordings.

New voice drafts require a same-site HttpOnly browser capability. The database retains only its digest and expiry. Anonymous recovery lasts up to two days in the original browser, and old anonymous drafts created before the migration cannot be recovered through public routes. A recording attached to a report uses existing authorized incident access for staff audio and transcript review. The capability expiry is an access deadline. Retention and deletion of stored recordings require a separate policy. The site and API should be staged under the same site and verified with secure cookies over HTTPS.

Voice transcript corrections are stored as distinct revisions. The original spoken transcript stays available, and re-extraction uses the current correction plus citizen follow-ups. The browser's revision check prevents an outdated edit from replacing a newer correction. Only the draft owner or authorized incident staff can view the revision history. Earlier edits from before migration 0045 cannot be reconstructed. Existing original and corrected text are preserved.

The voice reporter can review typed or pasted text without uploading audio. It can also use text recovered from browser speech if the transcription service is unavailable. Reporters can continue reviewing fields when extraction fails and leave unknown counts blank. The authorized Incident Desk identifies these as text sources and displays the submitted source text and counts. Submission requires connectivity. With browser session storage enabled, reloading the same tab can restore typed text, reviewed fields, the pinned location, and the submission retry key within two hours of the last saved edit. Separately entered contact fields and attachments are excluded from recovery. Three Chrome tests passed for extraction failure, reload and retry, and count corrections. Mobile microphone and provider behavior still require staging verification.

## Satellite map provider recovery

The shared map falls back to Esri satellite imagery if the Google Maps script fails to load within eight seconds. Selecting Google Satellite again retries a failed script load. The map keeps its selected coordinates across the switch. An isolated Chrome test simulated a stalled request and a retry failure and checked that the coordinates and external map link survived both. Live Google Maps authorization and imagery still require a restricted browser key and validation at the pilot origins.

## Citizen location confirmation

Manual and voice reporting use the same incident map and GPS confirmation. A browser GPS fix is held in the page until the reporter chooses to use it as the emergency location. Before that choice, the fix is excluded from geocoding and incident coverage queries. The confirmed pin displays its GPS accuracy radius, and changing the pin clears that estimate. Chrome tests used simulated geolocation and intercepted reverse geocoding. Physical mobile permission and accuracy checks remain open. An independent meeting point can be shared during manual or voice intake or after submission from private tracking.

## Private reporter meeting point

The private tracking page can submit an optional landmark or GPS fix as a separate meeting point for dispatch review. Migration 0046 stores it independently from incident and routing coordinates. The scoped Incident Detail endpoint exposes the latest point to dispatch and administrators. Public tracking, responder views, general notes, and event payloads exclude the point. The database tests verified authorization, retry idempotence, and unchanged incident coordinates. Pilot retention and crew communication procedures still need validation.

Manual and voice reports can save an optional meeting landmark or a separately selected GPS fix in the same transaction as the incident. The report uses its own incident coordinates for coverage. Meeting details entered in initial intake are excluded from typed voice draft recovery. Fifteen isolated backend tests, six headless Chrome tests, and the frontend build passed.

## Who the report is for

Manual, voice, and Quick SOS reports can identify the emergency as the reporter's own, someone nearby, or someone at another location. The field is optional and historical data stays unspecified. The manual and voice forms keep an emergency elsewhere separate from the reporter's GPS and retain this selection in typed voice draft recovery. Tests verified stored context, invalid value rejection, separate coordinates, three browser entry points, and draft recovery. The pilot still requires device and workflow validation.

## Citizen-controlled status sharing

A holder of the private tracking credential can create a status-only link from the tracking page and revoke it at any time. Each link expires after 24 hours and shows only the case number and status. The share token is kept in the link's fragment and submitted in the lookup request body. The database stores its digest. The full-access credential has separate expiry and replacement controls. Recovery is available for cases previously saved to a verified account. Browser tests used intercepted API calls, and the isolated PostgreSQL tests verified expiry, revocation, cross-case access control, and the active link limit.

## Full-access tracking links

Private tracking links expire after 30 days. Existing codes receive a 30-day grace period from migration 0049. The holder of an active code can replace it immediately and retry the replacement in the same page after response loss. The previous code is rejected on subsequent tracking reads and updates. Status-only grants have their own expiry and revocation controls. Reporters can recover lost or expired codes when they saved the case to a verified account before losing access. Tests exercised expiry, replaced codes, intake retries and tracking workflows against isolated PostgreSQL.

## Verified-account recovery

An active tracking holder can save the case to a verified account. Account recovery requires a matching saved case and issues a fresh 30-day code while retiring the previous code. It uses an authenticated browser session and CSRF checks for state changes. Cases without a previously saved account require an operating-partner procedure, which remains open for the pilot. Isolated tests verified recovery after expiry, denial for another account and an unverified account, and the local browser flow. No recovery messages were sent.

## Ambulance GPS freshness

Citizen tracking stops animated following and withholds ETA, distance, and the planned route once a consented ambulance GPS fix is older than 30 seconds. It preserves the last reported location with its time and measured accuracy when available. Missing GPS does not fall back to a dispatch or fleet position. During travel, a road estimate from dispatch is labeled with its origin. Incident Detail and the Dispatch follow-up queue show stale GPS. Physical-device reconnection, escalation outside the dashboard, and validation of live road ETA with a pilot routing provider still require work.

The Dispatch follow-up queue checks for delayed GPS every ten seconds while open. It alerts on consented fixes older than 30 seconds for vehicles travelling to the scene or transporting a patient, excludes demonstration cases, and scopes the results to the operator's organization. A fresh fix removes the warning on the next refresh. Verification used isolated PostgreSQL and simulated browser telemetry responses.

## Road ETA refresh

With OSRM, Google, or Mapbox configured, a consented fix from an en-route mission can trigger a road route refresh after telemetry is saved. Refresh attempts are limited to one per mission every 15 seconds. A result must correspond to the current incident pin and a fix no more than 30 seconds old. If a road provider is unavailable, the citizen page can show an explicitly labeled dispatch estimate when present and GPS remains fresh. A straight-line result cannot supply a road ETA. Tests simulated provider success and fallback. Local preview uses straight-line routing, and pilot provider and device validation remain open.

## Receiving hospital in private tracking

The private tracking view shows a receiving hospital when its acceptance and reservation are current, or when the hospital records an arrival or handover. A reservation past its deadline is withheld even before the expiry worker runs. Open referrals without acceptance show an awaiting-response message. Multiple patients can have separate destinations, and the display omits patient identifiers and notes. Tests covered multiple referrals, the expiry boundary, arrival, handover, and exclusion from status-only sharing. Partner authorization and communications procedures still require pilot validation.

## Dispatch updates to reporters

Authorized dispatch users can publish a plain-text update from Incident Detail. The latest 20 updates appear on the case's full private tracking page. Status-only share links omit them, and staff notes remain separate. A stored submission key makes retries idempotent. Local tests verified organization scoping, role checks, retry behavior, and the browser workflow with synthetic messages. Pilot partners still need to validate their content and communication procedures.

## Citizen incident summary PDF

The private tracking PDF uses the same hospital, milestone, and published-update visibility as the tracking page, and lists an ambulance only after a recorded departure. It includes TERA branding, UTC timestamps, and the reported location. The citizen document excludes the raw incident narrative, contact data, clinical notes, staff identifiers, records of audio processing, and transcripts. Generated bytes and authorization were verified using isolated records. The staff report remains a distinct authenticated download. Multilingual PDF fonts and document-handling procedures still need pilot validation.

Private tracking verifies the exact bytes of a citizen PDF issued after migration 0053. The browser computes the fingerprint locally and sends only that fingerprint. The server checks it against receipts belonging to the case, requires an active full-access tracking code, and returns the issue time for a match. Verification checks issuance, not the current case status or certification. Earlier PDFs have no stored receipt.

## Public pilot information

The public site links to reporting instructions, partner readiness, self-service support, Saathi resources, privacy controls, and pilot use. Saathi loads its reviewed library and offline download through the existing publication endpoints. Public copy distinguishes receipt of a report from assignment of assistance and links to India's official emergency number information. The privacy and pilot-use pages document the preview's controls. Deployment-specific policy and staffed support details still require partner approval. The routes were verified at a mobile viewport in Chrome.

## Account navigation

Registration, verification, password recovery, and password reset are directly reachable. Password reset revokes old sessions through the existing API. Successful account creation with an email outage leads to a new-code request instead of a delivery confirmation. The local checks used synthetic accounts and simulated mail. Production SMTP configuration and delivery still need staging validation.

## Citizen workspace

Signed-in citizens have dedicated home, saved-case, and profile pages. Saved case selection uses the verified-account recovery API. The profile endpoint reads and updates only the caller's name and optional phone, enforces existing session and CSRF controls, and rejects role or email updates. Account changes and saved-case navigation were verified with isolated tests. Verified citizens can also maintain emergency contacts and explicitly consent to storing self-reported health details.

## Optional citizen emergency profile

Only verified citizen accounts can access their emergency profile. Health storage requires consent, is labeled self-reported, and can be removed separately from emergency contacts. Profile values are excluded from routine account responses, reports and automatic communications. Isolated tests covered authorization, consent, removal, and browser editing with synthetic data. Incident-specific contact sharing is available with explicit consent. Health-data sharing and clinical verification remain open.

## Case-specific emergency contacts

The verified account that saved a case can share selected contacts with authorized dispatch for that case. Dispatch sees a snapshot while the incident is active. Editing the personal contact list does not edit the shared snapshot. Citizens can replace or withdraw it from the saved case. Health data is excluded. Tests covered consent, case ownership, staff scope, and withdrawal with synthetic contacts. No calls or messages were sent.

## Pilot coverage by emergency type

Pilot areas can record approved categories alongside coverage radius and staffed times. Older areas carry no inferred category approval. Category-aware coverage is recorded at intake and remains historical. When `PILOT_DISPATCH_ENFORCED=true`, the dispatch and reassignment APIs check the current staffed area for a verified case and the assigning organization. Local tests enabled the gate against synthetic approvals. The preview leaves enforcement disabled pending partner configuration. Recurring staffing and participating organization approval still require pilot validation.

## Recurring staffed shifts

Administrators can define weekly shifts in an IANA time zone within each approved pilot date range. Coverage starts at the scheduled minute and ends at the closing minute, including overnight shifts. Citizen coverage and the optional pilot assignment gate share this evaluation. Tests used synthetic boundaries and a local browser. The container package change still needs a staging image build. A live operator check-in now complements the schedule. Partner rostering approval remains open.

## Operator desk check-in

Verified operators explicitly check in from the workspace. The lease is scoped to their authenticated session family and current organization, renewed by a visible tab every 30 seconds, and expires after 90 seconds without renewal. Checkout and logout remove coverage eligibility. When pilot enforcement is enabled, a scheduled area requires at least one current operator check-in to advertise coverage or assign a mission. Synthetic tests covered renewal, timeout, sign-out, and cross-organization exclusion. Partner roster and physical desk procedures still need validation.

## Organization readiness approval

Public pilot coverage requires both an enabled service area and a matching operating approval. Administrators review the area revision and record a policy reference, readiness evidence, escalation contact, and fallback procedure. Material configuration changes require fresh approval. Suspension immediately withholds advertised coverage and, when pilot enforcement is enabled, prevents new assignments while preserving records. Existing areas receive no inferred approval. Tests used synthetic organizations. Partner sign-off and field readiness validation remain open.

## Pilot receiving relationships

Administrators select approved operational hospitals for each pilot organization. A material change to that list requires a new operating review. In enforced pilot mode, new referrals require a hospital from the reviewed list, and hospitals under diversion are excluded. The check applies to new referrals, so staff can continue monitoring or resolving existing referrals. Tests verified an empty list, the review boundary after changes, and an allowed referral using synthetic records only.

## Integrated local acceptance

The local regression passed 205 backend tests, nine frontend unit tests, and the production frontend build. Chrome passed 44 scenarios in the broad run and two in isolated follow-up runs. The full lifecycle verified offline responder acknowledgement, hospital reservation through handover, and citizen tracking after closure and reload. The Google Maps outage check intercepted requests with a synthetic key and verified the fallback. The build reported that a JavaScript chunk exceeded Vite's 500 kB advisory threshold.

The preview returned HTTP 200 at http://127.0.0.1:5173/ and reported a healthy database and Redis rate limiter. Real microphone and speech provider behavior, authorized Google satellite and routing access, mobile background behavior, production notifications, staging recovery and load, and pilot approvals still require external validation.

## Two-ambulance and two-hospital acceptance

Chrome completed the original single-crew workflow and a separate two-crew drill on a freshly migrated local test database. The dispatcher registered two patients and assigned them to separate ambulances. The hospital queues displayed the patient referred to each facility. Both facilities independently reserved a bed, recorded arrival, and confirmed handover. The remaining active unit prevented the operator closure action after the first crew completed. The operator closed the incident after the second crew finished and the citizen tracking page reflected it. Ten targeted workflow and GPS API tests passed. The drill used synthetic staff, patients, facilities, and vehicles. Live map positions and receiving procedures remain part of staging and partner acceptance.

## Patient and referral access in a shared incident

The Chrome drill verified incident detail, patient and triage reads, the referral list, and REST notifications while signed in as both assigned crews and both receiving facilities. On the shared incident, the two responders saw their own mission and each portal saw its own patient's records, referral events, and crew assignment. A hospital can receive mission updates for the crew linked to its current patient referral. Realtime replay and PDF event history use the same event filtering as the checked history endpoints. Deployment-wide privacy review and partner authorization remain open.

## Worker supervision

The admin System page reports the reservation and responder email workers' latest successful or failed processing cycles. Redis expires a worker's heartbeat after 90 seconds, and the page refreshes every 15 seconds. A shared heartbeat describes the worker service and can be renewed by any replica. SMTP acceptance remains a separate outbox count. Isolated tests exercised error, missing heartbeat, disabled email, and unavailable Redis states, and Chrome displayed current heartbeats from both worker loops. The Compose environment was updated for shared Redis. Docker was unavailable on this host, so Compose startup and external alert routing still need staging validation.

## Dependency readiness

The Compose backend gate checks PostgreSQL, Redis, a write to the recordings volume, and bucket access when object storage is configured. The bucket probe uses the configured application credentials. It checks bucket access, while staging still needs a private-object write and read with the deployment role. Local-volume mode skips object storage entirely. The health endpoint continues to report Redis fallback, while readiness returns 503 on a lost required dependency. The metrics endpoint returns 503 when a database failure prevents collecting service counts. All 208 backend tests, six browser portal checks, and the frontend build passed. The Compose declaration parsed locally. The Podman VM reported startup, then stopped and refused API connections, so running container startup remains unverified.

## Safe-count confirmation from ambiguous transcripts

The voice review offers explicit confirmation when the transcript appears to say a numbered group was “self.” Until confirmation, those people are excluded from the confirmed safe field. The action adds the correction to the transcript for extraction and review. The recorded workflow uses the versioned correction API. A typed-recovery Chrome drill ran the local extraction and submission endpoints and checked the saved counts through the operator API. Targeted backend tests also verified subtraction across different totals, a zero assistance result, self-transport wording, and a simulated provider that guessed a safe count. Live microphone and speech-provider verification remain open.

## Recorded audio on the local model

Chrome fed two synthetic English audio files through its microphone interface. The normal application captured and uploaded the recordings, the installed Whisper model transcribed them, and the real isolated APIs stored the drafts and attached both recordings to reported incidents. Browser and operator API checks confirmed 20 / 10 / 10 for Maple Bridge and 16 / 3 / 13 for Oak Street, in total / safe / assistance order. The review reloaded successfully before submission, and the persisted recording duration was available to staff. Forty-five targeted backend tests passed. The browser test uses the optional WAV paths in `frontend/e2e/recorded-voice-local.spec.ts`; it relied on synthetic audio and local services. Physical devices, additional languages and accents, and a deployed provider still need verification.

## Exact pin acceptance during imagery outages

The report map falls back to street mode on a satellite tile error or timeout, preserving the existing pin. Voice review supports direct latitude and longitude entry when imagery is unavailable. In Chrome, two synthetic audio cases used local speech transcription, then selected a map pin and submitted the report. The dispatch API returned the exact submitted coordinates and the calculated assistance count for each case. Provider failures and the map tile fallback were exercised with intercepted responses. Live Google imagery and physical GPS accuracy remain open.

## Realtime fallback and native background location

The staff workspace refreshes active queries during WebSocket interruption and reconnects with bounded backoff. An isolated Chrome drill verified that a newly submitted report appeared during the outage and live updates resumed afterward. Both dispatch lifecycle drills also passed.

The native responder project now supports user-initiated background GPS for one active mission. It requests device permissions and stores only the expiring mission grant for the background task. The task skips stale fixes and ends after session expiry or an authorization rejection. The mobile TypeScript check, Android and iOS bundle exports, and native configuration inspection passed. OS behavior and delivery with the screen locked still require native builds and physical devices. The implementation uses the [Expo SDK 56 Location API](https://docs.expo.dev/versions/v56.0.0/sdk/location/) and [Expo SDK 56 TaskManager](https://docs.expo.dev/versions/v56.0.0/sdk/task-manager/).

## Native responder push notifications

Migration 0061 adds responder push opt-in and queues generic inbox alerts in the mission transaction. The notifications worker stores the Expo submission ticket and reconciles its later provider receipt. Receipt acceptance shows provider handoff. The in-app inbox records the responder's own read action separately. The feature is disabled by default. A native build needs `EXPO_PUBLIC_TERA_EXPO_PROJECT_ID`, approved APNs and FCM credentials, and an authorized server with `RESPONDER_PUSH_NOTIFICATIONS=true`. Enable the notifications worker profile and configure `EXPO_PUSH_ACCESS_TOKEN` when the Expo project requires it. Local tests verified native-only registration, a simulated receipt, and cleanup on sign-out. Live delivery remains open. [Expo push setup](https://docs.expo.dev/push-notifications/push-notifications-setup/) · [Expo delivery receipts](https://docs.expo.dev/push-notifications/sending-notifications/).

## Service complaints, backup monitoring, and portal loading

An isolated Chrome workflow confirmed that a verified citizen could submit a service complaint, an administrator could review and resolve it, and the submitting citizen could see the response after reload. Unauthorized account checks passed. Complaint text is stored privately and excluded from status audit payloads.

The latest recovery drill used native PostgreSQL tools. It verified a successful dump, a controlled failed dump, and restoration into a newly created empty test database. The restored data included a resolved complaint and the revision 0062 schema. The administrator dashboard displayed the failure marker and the previous successful timestamp. Staging scheduling, private object storage recovery, and database role grants remain open.

The staff workspace now loads operational and admin code on demand. The Vite entry chunk fell from 712.94 kB to 538.55 kB minified. The demo bundle includes research code that the production-mode output omits. The full backend suite passed 216 tests. The seven final portal and complaint Chrome checks passed. Browser timing, Lighthouse, and staged load acceptance remain open.

## Role entry points and safe fleet maintenance

All six roles reached their assigned workspaces in Chrome. Non-admin roles were denied the Resources screen. The single- and two-crew lifecycle drills passed. The administrator also completed a synthetic ambulance removal and return to service in Chrome. Backend checks confirmed that a vehicle with a live mission cannot be taken out of service, a cancelled mission does not block maintenance, and a crew must reconfirm readiness after the vehicle returns. Operator and analyst fleet lists remain organization-scoped. The six-role workflow and handoff guide is in [the feature matrix](FEATURE_MATRIX.md).
