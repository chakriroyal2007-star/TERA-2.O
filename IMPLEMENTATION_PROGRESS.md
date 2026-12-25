# TERA 3.0 implementation progress

The existing React, FastAPI and PostgreSQL workspace is the starting point. Work is local. No production deployment, emergency-service contact, or production data changes were authorized or performed.

- [x] Inventory the existing operational, research, deployment, and test components.
- [x] Gate DBMS Studio routes and evaluation login behind the research configuration.
- [x] Refuse production startup with automated speech testing enabled.
- [x] Add a pilot notice and direct emergency calling action to the homepage.
- [x] Implement organization activation, category-specific coverage, staffed desk check-in, and optional dispatch enforcement.
- [x] Implement patient-level dispatch, independent referrals, reservation recovery, and closure checks. Verify single- and two-crew handover locally.
- [x] Implement public intake, private tracking, account recovery, and local browser acceptance for the citizen workflows.
- [x] Implement voice review and typed recovery, Saathi administration, and publication controls. Verify the recorded-audio workflows locally.
- [x] Implement the native responder app with offline receipts, background GPS, and push registration. Export Android and iOS bundles locally.
- [x] Implement durable inbox, email and push delivery queues, organization operations, and worker and backup monitors.
- [ ] Verify staffed coverage, cross-organization access, citizen accessibility, and multilingual speech in the target staging and pilot environments.
- [ ] Verify signed native builds on physical devices, including background GPS, offline behavior, and push delivery.
- [ ] Run the Compose drill and complete deployed staging performance, worker recovery, and database and private object storage restoration checks.
- [ ] Obtain integration, clinical, privacy and operating partner approvals.

See [audit](docs/CURRENT_STATE_AUDIT.md), [roadmap](docs/IMPLEMENTATION_ROADMAP.md), [feature matrix](docs/FEATURE_MATRIX.md), and [readiness evidence](docs/PRODUCTION_READINESS.md).

## Workflow correctness

- [x] Apply the same closure checks to dedicated closure and generic status updates.
- [x] Reject closure with unresolved registered patients, active missions, or open referrals.
- [x] Allow transport progress after hospital arrival, and require a confirmed handover for mission completion.
- [x] Link selected patients to their own missions at dispatch and check their referrals before mission progression. See the patient disposition and multi-unit entries below for additional checks.

## Phase 3 and Phase 4 continuation

- [x] Migration 0025 adds an optional patient-to-mission relationship without assigning historical patients by inference.
- [x] Dispatch can select registered patients, validates ambulance capacity, and checks the mission's own patient referrals before progression.
- [x] Reassignment transfers registered patients only when the replacement can accommodate them.
- [x] Reading the patient list no longer creates a synthetic primary patient.
- [ ] Finish organization-access acceptance across every portal. The two-crew drill now validates patient, referral, and notification visibility for responders and hospitals.
- [x] Display each active unit and its controls in Incident Detail. Include each unit's available location, route and receiving destinations on the incident map.
- [x] Verify independent patient-to-unit assignments and separate hospital handovers in a two-ambulance, two-hospital browser drill. Verify closure stays unavailable during the second active mission.

## Access, citizen intake, and referral follow-up

- [x] Scope the incident register before applying a requested hospital filter. Responder entries require a mission assigned to that responder.
- [x] Remove cross-organization fallback from hospital profile lookup.
- [x] Open voice and manual reporting directly at `/report/voice` and `/report/manual`.
- [x] Remove citizen-selected priority and destination hospital from manual intake. Operators assess priority and coordinate referrals.
- [x] Use a registered patient's own mission for hospital referral routing and status.
- [ ] Implement and validate verified service-area activation, SOS, native mobile, durable notifications, and remaining operational acceptance.

## Quick SOS intake

- [x] Add a public Quick SOS route with landmark and incident description.
- [x] Submit through existing persisted incident intake with a stable retry key.
- [x] Verify Chrome failure, retry, and tracking confirmation states with an intercepted API response. No incident was submitted by the browser check.
- [ ] Verify staffed service coverage and operational acceptance for SOS.

## Staffed pilot coverage

- [x] Migration 0026 persists a pilot service radius, approval reference, timed staffing window, and explicit activation flag per organization.
- [x] Administrators configure coverage from Resources. Public reporting checks a selected pin and shows staffed coverage or emergency calling guidance.
- [x] Verify administrator authorization, location boundary, inactive and expired windows against isolated PostgreSQL.
- [x] Add documented administrator pilot approval, recurring shifts, supported emergency categories, and live operator check-in.
- [ ] Validate partner onboarding and readiness procedures in the field.
- [ ] Keep verified pilot coverage separate from dispatch authorization. A coverage match currently conveys scheduled coverage only.

- [x] Administrators can reopen saved pilot settings, view the existing staffed window and activation state, and edit or deactivate using the prefilled form. The configuration read endpoint is administrator-only.

## Responder assignment decline

- [x] Migration 0027 gives responders permission to decline their own unacknowledged assignment with a reason. An acknowledged mission remains under dispatch control.
- [x] Field missions exposes the decline action. Declining releases the crew and vehicle, records an incident event, and returns the incident to the verified queue when no other unit remains active.
- [x] Verify decline, redispatch, and rejection after acknowledgement against isolated PostgreSQL and Redis. Fifteen backend workflow tests, nine frontend tests, and the frontend build passed.
- [x] Show operator and administrator ambulance assignment history in Incident Detail, including previous unit, cancellation reason and replacement assignment. The isolated decline regression verifies history ordering and excludes this additional response field's records for responders.

## Coverage at report intake

- [x] Migration 0028 stores coverage at receipt for manual, SOS and voice reporting. Earlier cases retain a null value.
- [x] Show dispatchers whether the incident pin was within staffed coverage, outside staffed coverage, or missing at intake. Show immediate calling guidance after a public report outside the staffed area.
- [x] Verify covered, outside, and unknown snapshots persist after service-area deactivation. Seventeen backend intake/workflow tests and nine frontend tests passed.
- [ ] Verify operating-partner coverage, staffing and protocol acceptance. Coverage does not automatically assign a responder.

## Citizen tracking milestones

- [x] Label assignment, acceptance, travel, arrival, and hospital handover as distinct recorded milestones.
- [x] Withhold vehicle details and ETA until the crew has started travelling. Preserve cancellation and replacement milestones so the earlier assignment remains understandable.
- [x] Verify assignment, acceptance and travel through isolated APIs. Nineteen backend tests, nine frontend tests and the production frontend build passed.

## Citizen cancellation review

- [x] A private tracking link can request cancellation without changing incident state. Retries while pending do not duplicate the request.
- [x] Dispatch can accept or decline and record its reason. Active missions and open referrals must be resolved first. The public timeline exposes the decision without the internal note.
- [x] Migration 0029 grants operators the review permission. Seventeen isolated workflow tests and nine frontend tests passed.
- [x] Add a paginated cancellation queue to the operator incident desk. The server scopes the filter to the caller's authorized incidents, excludes reviewed and terminal reports, and denies access to non-dispatch roles. Seventeen backend tests and nine frontend tests passed.

## Concurrent intake and case IDs

- [x] Migration 0030 allocates new PostgreSQL case numbers with a database sequence initialized above legacy numeric case IDs. Existing IDs remain readable.
- [x] Submit 100 concurrent synthetic reports through the FastAPI ASGI app using ten synthetic client addresses and isolated PostgreSQL and Redis. All 100 returned 201 and every returned ID and case number matched a stored row. Batch duration 0.622 s and p95 0.617 s for this local, in-process run.
- [ ] Repeat the performance test on deployed staging across the actual network, worker count, storage configuration, and representative operating load.

## Recovery safeguards

- [x] Publish only validated private database archives. Failed dumps leave no published backup.
- [x] Use one transactional Compose restore path with an empty-target guard. Reject legacy SQL archives at the old restore entry point.
- [x] Verify shell syntax and recovery command behavior with isolated CLI stubs.
- [x] Run an actual native PostgreSQL 16.16 archive recovery into an isolated empty database. Verify an incident, reservation, evidence reference and separately restored fixture object, case ID sequence, and migration revision.
- [ ] Repeat recovery with staging Compose, private object storage, role grants, and operational recovery targets.

## Saathi clinical publication

- [x] Import seed protocols and translations as drafts for clinical review. The importer only adds steps and translations to draft versions.
- [x] Use an approved, unexpired protocol version for the public catalog, new guided sessions, ongoing session steps, and the provider's protocol lookup. Serve a translated instruction only after its medical review is verified.
- [x] Commit protocol review and its audit entry together.
- [ ] Reconcile existing protocol and translation approval records with actual reviewer attestations. Verify the independent chat, static guidance, and video paths before clinical acceptance.
- [x] Run the isolated backend suite with 151 passing tests, then rerun all 10 focused Saathi tests with the added voice-tool assertions. Confirm HTTP 200 from the restarted local API, protocol catalog, and web homepage.
- [x] Gate independent citizen chat, source-guidance, and preview-video routes outside development. Text updates persist, and the citizen chat and assistance responses suppress earlier generated assistant content and preview videos. The updated guidance panel displays only available source links.
- [x] Verify the production-mode guard with a development-to-production session resume fixture. Twenty-three focused backend tests passed and the frontend production build completed.
- [ ] Complete the clinical audit of legacy guided-session detail and provider entry points, including offline video rights.

## Reviewed Saathi educational videos

- [x] Migration 0031 stores draft versions by video and language, author, source, reviewer qualification, review date, and next review date. A separate authorized administrator records approval. Draft, rejected, retired, and expired versions are absent from public endpoints.
- [x] Add a reviewed video library to the Saathi page, filtered by the selected language. Keep the legacy video matcher in the development preview only.
- [x] Verify migration and publication with two isolated fixture administrators, including self-approval rejection, language filtering, expiry, and retirement. Four focused tests passed and the frontend build completed.
- [x] Add an administrator review screen for drafting, independent approval or rejection, and retirement. A headless Chrome test verified the author and reviewer flows with synthetic API responses.
- [ ] Validate actual video sources and reviewer credentials, and support licensed offline educational packages.

## Offline Saathi text guide

- [x] Migration 0032 adds an explicit offline distribution rights reference to a reviewed protocol version. The download requires recorded approval, a verified source, an unexpired review date, and a rights reference on the latest approved version.
- [x] Add an English HTML download in Saathi. The standalone file includes source and version information, precautions and step warnings. The file checks the device clock when opened and hides instructions after the earlier of seven days or the earliest included review deadline.
- [ ] Obtain and enter real offline distribution permissions and clinical approvals. Verify downloaded files on representative devices, and review localized packages and video rights independently.
- [x] Ten focused backend tests passed, including an isolated licensed fixture download and expired review rejection. The frontend production build passed. The restarted local homepage returned HTTP 200 and the empty guide endpoint correctly returned HTTP 404.

## Saathi session history

- [x] Recheck the session's pinned protocol approval and review date before replaying or advancing clinical steps. Validate stored actions against the currently reviewed instruction for their language. Keep historical records in storage and continue showing citizen updates after expiry.
- [x] Prevent phrases such as “I have not completed it” from advancing a clinical step. Describe escalation as a recorded urgent update until dispatch delivery is verified.
- [x] Thirteen focused backend tests passed, including active guidance, expiry, historical preservation, and no further step after expiry.
- [ ] Verify external voice agent configuration and all provider-led guidance paths under staging credentials.

## Saathi voice provider readiness

- [x] Disable outbound callbacks by default and require a dedicated Voice Agents key, explicit workspace and connection settings, and a configured agent version. Enabled callback requests require a matching private tracking link, callback consent, AI disclosure acknowledgement, and recording consent.
- [x] Remove fabricated provider browser tokens and connected statuses. Keep recorded browser speech and local transcription available independently of live callbacks.
- [x] Twelve isolated Saathi tests passed, including speech-key-only callback rejection and browser transcription. No live calls were placed.
- [ ] Verify the provider agent's clinical content, consent and recording behavior, callback outcome delivery, and duplicate-request handling during an authorized staging integration.

## Responder offline progress

- [x] Migration 0033 records durable receipts for assigned responders' queued acceptance, travel, and manually confirmed arrival. Apply the transition and receipt in one transaction. Repeat the receipt on retry even after the mission has advanced, and reject out-of-order or stale updates.
- [x] Preserve one pending eligible update per responder and mission in the web portal, display it separately from dispatch-confirmed status, retry on reconnection, and require review before discarding conflicts. Progress notes, patient transport and handover remain online actions.
- [x] Eighteen isolated backend tests passed. A Chrome test with a synthetic mission and simulated reconnection verified that a saved update survives reload and sends once. The frontend production build completed.
- [ ] Verify native device and GPS behavior. The local machine has Apple Command Line Tools and no selected Xcode installation for an iOS build.

## React Native responder app

- [x] Add the Expo project, pinned dependency lockfile, native configuration, setup notes, and source for responder sign-in, assigned mission review, decline, basic progress, navigation, and explicit foreground GPS sharing with accuracy feedback.
- [x] Add short-lived native access tokens scoped to responder mission operations. Test separate token audiences, refusal for other roles, durable progress receipts, and logout revocation.
- [x] Store minimal unsynced mission updates in device secure storage, show them separately from confirmed status, and retry in the foreground after sign-in.
- [ ] Verify background location, push notifications, shift readiness, operator communication, and network loss on physical Android and iOS devices.
- [x] Eleven isolated backend tests passed, including a native-token mission update. The mobile TypeScript check and Expo exports for Android and iOS passed. The restarted web homepage and API health endpoint both returned HTTP 200.

## Responder shifts and vehicle readiness

- [x] Migration 0034 records open and ended shifts, the selected vehicle, readiness confirmation, and availability. Prevent concurrent open shifts for the same responder or vehicle.
- [x] Gate dispatch and reassignment for responders who use shifts. Require a ready, available shift and its reserved vehicle. Preserve dispatch for existing responders who have never started a shift when the vehicle is unreserved.
- [x] Expose shift controls in the mobile app and show reserved vehicle registration in the operator's responder choices.
- [x] Twelve isolated tests passed, including cross-organization vehicle denial, reservation conflicts, readiness gating, and inability to end a shift during an active mission.
- [x] Apply shift eligibility to operational dispatch recommendations. Exclude vehicles reserved to unavailable crews, busy resources, and vehicles outside the incident organization. For an unreserved vehicle, require an eligible legacy responder in the organization and disclose that readiness needs confirmation.
- [x] Seventeen backend tests passed across dispatch ranking, shifts, pilot operations, and research optimization. The web production build completed.
- [ ] Verify the workflow on real responder devices and verify candidate recommendations against staging fleet and shift data.

## Responder support requests

- [x] Migration 0035 stores backup requests, delay reports, and breakdown reports separately from mission status. Restrict submission to the assigned responder and review to authorized dispatch staff. Prevent retries or repeated submissions from creating duplicate open requests.
- [x] Add support forms to the web and mobile responder views and a dispatch queue to the web mission workspace. Dispatch acknowledges and resolves requests with a note visible to the responder. Request details are outside the citizen tracking timeline.
- [ ] Verify acknowledgement with real devices and staging operators. Deliver push notifications and integrate authorized replacement vehicle and backup crew workflows. The support request itself does not assign resources or contact emergency services.
- [x] Twelve isolated backend tests and two Chrome tests with synthetic API responses passed. The web production build and Android and iOS JavaScript bundles completed. The restarted local mission page and API health check returned HTTP 200.

## Responder assignment inbox

- [x] Migration 0036 stores private assignment, replacement assignment, reassignment and operator cancellation notifications in the same transaction as the associated mission change. Existing unacknowledged missions receive an inbox entry during migration.
- [x] Add web and mobile inboxes with unread counts, current mission status, and a read action that leaves mission acceptance unchanged. Native foreground refresh and reconnect polling recover missed notices from PostgreSQL.
- [ ] Verify push delivery and receipts on physical devices and test staging notification capacity.
- [x] Thirteen isolated backend tests and three headless Chrome tests with synthetic responses passed. The web production build and both mobile JavaScript exports passed. The updated Missions page and API health endpoint returned HTTP 200.

## Responder email delivery outbox

- [x] Migration 0037 adds a transactional email outbox for responder mission notices when explicitly enabled. Email is disabled by default and excluded from demo mode. The email body points to the workspace without reproducing case or patient details.
- [x] Add a PostgreSQL-backed worker with locked claims, expiring leases, fenced completions, exponential retries, terminal results, and stale-notice suppression. Use a stable SMTP Message-ID and report server acceptance separately from delivery.
- [x] Add an opt-in Compose worker profile and administrator queue status counts. Test with synthetic provider outcomes and a loopback SMTP sink. No external email was sent.
- [ ] Verify Compose worker orchestration and real provider integration in an authorized staging environment. Push, SMS, and other channels, provider delivery receipts, and fallback/escalation policies remain open.
- [x] Sixteen isolated backend tests and the web production build passed. The restarted website and API health endpoint returned HTTP 200.

## Hospital emergency access and patient destinations

- [x] Migration 0038 adds an emergency entrance coordinate pair, ambulance access instructions, and a confirmation timestamp and reviewer. The verified hospital coordinator can place the pin on the existing map and fine-tune both coordinates.
- [x] Use the confirmed entrance for new referral route estimates and for directions after hospital acceptance. Associate mission destinations with the referrals for the patients assigned to that mission, and show each destination when there are multiple. Pending referrals show their status without a transport directions link.
- [x] Migration 0039 replaces the old incident-wide open-referral index with separate uniqueness rules for each registered patient and legacy incident-only referrals. Distinct patients can have concurrent open referrals.
- [ ] Verify actual entrance locations, live imagery and routing, and the workflow with hospital partners. Stage confirmation before changing real emergency navigation.
- [x] Twenty isolated backend tests passed, including distinct patient referrals through the API and emergency entrance navigation after acceptance. The web and Android and iOS JavaScript builds passed. The local hospital portal and API returned HTTP 200.

## Hospital reservation lifecycle

- [x] Migration 0040 records deadlines and releases for new hospital reservations. Existing reservations without a deadline retain their recorded capacity until explicitly renewed or released.
- [x] Coordinators can renew an accepted reservation or release its bed with a reason. Expiry and cancellation release capacity once and write capacity history. Confirmed arrival clears the automatic deadline, and handover converts the reservation into occupancy.
- [x] Block expired directions, arrival, and transport transitions while waiting for the cleanup worker. Add deadline warnings and renewal controls to the hospital portal. Add an automatic reservation worker to Compose.
- [ ] Confirm the reservation window with hospital partners, and verify the Compose worker and escalation for a transport still in progress when a bed expires. Verify a rollback plan before downgrading after released reservations exist.
- [x] Twenty-three isolated backend tests passed. The web production build and both mobile JavaScript exports passed. The local hospital portal and API returned HTTP 200 after migration.

## Hospital capacity freshness

- [x] Migration 0041 records the actor and timestamp for each capacity category confirmation. Reject new totals below occupied, reserved, and out-of-service beds. Preserve legacy values with no inferred confirmation.
- [x] Show recorded counts, freshness, and confirmation dates in hospital operations. Exclude stale or unconfirmed bed counts from hospital ranking credit and exclude closed departments from recommendation totals.
- [x] Remove the fixed demo bed-total fallback and guessed hospital ETAs from the tested recommendation paths. Show straight-line distance only with coordinates. Road estimates can be calculated when a referral is created.
- [ ] Verify the freshness window with hospital partners and reconcile legacy capacity rows before validating the database constraint across existing data.
- [x] Fifteen isolated backend tests and the web production build passed. The updated hospital portal and API returned HTTP 200.

## Dispatch follow-up for lost hospital reservations

- [x] Surface expired and cancelled reservations in the operator Incident Desk. Detect overdue reservations before the cleanup worker runs and prioritize incidents where the affected patient is in transport.
- [x] Show when the same patient's replacement is awaiting a hospital decision. Clear the alert when that replacement is accepted, while retaining alerts for other affected patients and keeping all referral records.
- [ ] Verify dispatch acknowledgement, alternate routing, and escalation with hospital partners on staging. Alerts do not change the vehicle route or contact outside services.
- [x] Sixteen isolated backend tests and the web production build passed. The local website and API returned HTTP 200 after restart.

## Patient disposition without transport

- [x] Migration 0042 stores the dispatch actor, time, and reason for a manually documented non-transport outcome. Require a crew-confirmed scene arrival and resolve any open referral before recording the outcome.
- [x] Allow the assigned responder or dispatch to complete an on-scene mission without transport once every assigned patient has a documented non-transport outcome. Closure still requires all patients to have a final outcome, no active missions, and no open referrals. Mixed missions continue through the existing transport and handover checks for the transported patients.
- [x] Add the dispatch workflow and web and mobile mission completion controls. Keep the decision reason out of citizen tracking. Preserve finalized patients on their original mission during reassignment.
- [x] Add an administrator correction while the crew remains on scene. Reject stale corrections and preserve the original decision, actor, and timestamp together with the correction reason in the restricted audit trail.
- [ ] Validate clinical and operating authorization in staging and verify device receipt of the disposition. Corrections after completion require a separate case review.
- [x] The full isolated backend suite passed with 175 tests. Two headless Chrome checks with synthetic API responses passed, as did the web build and Android and iOS JavaScript exports. The restarted local Missions page and API returned HTTP 200.
- [x] Fourteen focused backend tests passed after the supervisor correction. The web production build completed and the restarted Incident Desk and API returned HTTP 200.

## Voice count corrections and location review

- [x] Recognize explicit count corrections in local extraction, including unpunctuated English transcripts. Recalculate the people needing assistance using the corrected facts. Conflicting statements without a clear correction still prompt clarification. An ambiguous “self” transcription does not count anyone as safe until clarified.
- [x] Use the same local rules for synthetic speech regression tests and for the production fallback. Preserve explicit injury counts and leave the total needing help unknown when the transcript does not establish it.
- [x] Preserve the selected coordinates and pickup address during voice re-extraction. Keep reviewed assistance counts, including zero, when switching to the manual form. Verify that submission sends zero as a number and retains the selected pin.
- [x] Thirty focused backend tests, one headless Chrome check with synthetic responses, and the web production build passed.
- [ ] Verify bilingual and multilingual corrections with representative recordings and the configured staging speech provider.

## Private voice draft recovery

- [x] Migration 0044 binds a new anonymous recording to its browser with a two-day HttpOnly cookie. Check authorization for metadata, audio, transcription jobs, transcript updates, and both report submission paths. Submitted recordings remain accessible through authorized staff incident workflows and cannot be edited through the draft routes.
- [x] Serialize draft mutations and preserve the corrected transcript when transcription is retried. Expired or older anonymous drafts with no browser proof must be recorded again. The original database records remain preserved.
- [x] Thirty-two isolated voice tests passed, including unauthorized browser rejection, expiry, retry persistence, and immutable submission.
- [ ] Validate flow across browsers and the deployed same-site frontend/API setup, and verify the operational retention policy for stored recordings.
- [x] Remove automatic credential submissions from public landing role links. Role links now open the ordinary sign-in page. A Chrome test verified no login request is sent by following the link. The voice draft recovery Chrome regression and web production build also passed.
- [x] The full isolated backend regression suite passed with 180 tests. The restarted local voice report and API returned HTTP 200.

## Voice transcript revision history

- [x] Migration 0045 adds append-only transcript revisions for draft review and final submission. Preserve the original spoken transcript and retain the previous and corrected text for meaningful edits.
- [x] Show the latest 25 revisions in the original browser's draft and the authorized staff incident view. Reject stale edits and stale submissions when the browser presents an earlier revision. Identical retries do not add revisions.
- [x] Re-extraction uses the active corrected transcript and saved citizen follow-ups, with old revisions retained for review. Forty focused backend tests and a headless Chrome check passed.
- [ ] Apply the organization's approved audio and transcript retention rules and validate the review workflow with real recordings in staging.
- [x] The web production build passed. The local voice report and API returned HTTP 200 after the revision migration.

## Guided text recovery for voice intake

- [x] Add typing and paste entry inside the voice report, including after a microphone or transcription problem. Reuse the review form with auto-fill when available. Keep the typed details, location, and editable count fields when extraction fails.
- [x] Store the confirmed guided text and known counts on submission. Distinguish typed reports and browser speech text from uploaded recordings in the authorized Incident Desk. No recording or assumed casualty count is generated.
- [ ] Verify microphone permission and speech-provider failure behavior on representative mobile browsers during staging. This fallback needs connectivity to submit the report.
- [x] Thirty focused backend tests and two headless Chrome tests passed, including submission after simulated extraction failure and preservation of an explicit zero. The web build passed, and the local voice report and API returned HTTP 200.

- [x] Restore typed and reviewed voice-report drafts after a same-tab reload. Preserve the pin, explicit zero, and submission retry key. Session recovery expires after two hours of inactivity and excludes separately entered contact fields and attachments. Three Chrome regression tests and the frontend build passed.

## Satellite map recovery

- [x] Fall back to Esri satellite imagery when the embedded Google Maps script stalls or fails. Retry script loading when the user selects Google Satellite again. All mounted maps receive Google authorization failures.
- [x] A headless Chrome test with intercepted provider requests verified the automatic fallback, a fresh script request on retry, and preservation of the exact incident coordinates and Google Maps link. The frontend build passed.
- [ ] Verify provider authorization and imagery with the restricted key and origins intended for the pilot.

## Citizen GPS confirmation

- [x] Manual and voice reporting share one location control. The device GPS position stays local until the citizen explicitly uses it as the emergency location. Dismissing it leaves a previously selected pin intact.
- [x] Show the browser's estimate of GPS accuracy as a distance and draw the radius around the confirmed pin on the shared map. Replacing the pin clears the earlier accuracy estimate.
- [x] Four headless Chrome tests passed for GPS confirmation and voice regressions, and the frontend build passed. GPS was simulated and the browser intercepted reverse geocoding.
- [ ] Verify permission and accuracy behavior on physical mobile devices. Initial manual and voice intake and private tracking now support separate meeting points.

## Private reporter meeting point

- [x] Migration 0046 creates a separate, optional record for meeting landmarks and GPS submitted from private tracking. The incident pin and routing remain independent. Authorized dispatch staff can review the latest meeting point in Incident Detail.
- [x] Retrying the same submission key returns the prior receipt. Public tracking, responder views, general notes, and event payloads exclude meeting coordinates.
- [x] Eleven isolated PostgreSQL workflow tests, two Chrome tests, and the frontend build passed. The browser tests intercepted submission and used synthetic GPS.
- [ ] Verify custody, retention, and crew communication procedures in the partner pilot.

- [x] Save an optional meeting landmark or separately confirmed GPS fix during manual and voice intake, atomically with incident creation. Fifteen backend tests and six Chrome tests passed, including incident-pin preservation, deduplication, and both front-end submission paths. The frontend build passed.

## Reporting for someone else

- [x] Manual, voice, and Quick SOS intake offer an optional choice for self, someone nearby, or someone at another location. Migration 0047 stores the choice and leaves older reports unspecified. Incident Detail shows the selected context.
- [x] For an emergency elsewhere, the reporter's GPS can be shared as a crew meeting point. The incident location uses its own address or pin. Typed voice drafts retain the selected context on reload.
- [x] Fifteen isolated backend tests, six Chrome tests, and the frontend build passed. Applied migration 0047 to the local preview.

## Citizen-controlled status sharing

- [x] Private tracking holders can create and revoke a separate status link. Migration 0048 stores the token digest, expiry, and revocation state. Links expire after 24 hours, and each case can have up to five active links.
- [x] A share exposes only the case number and status. It cannot access private tracking, map coordinates, contacts, evidence, or update actions. Tested revocation, expiry, cross-case rejection, and the active link limit.
- [x] Fourteen isolated backend tests, two Chrome tests, and the frontend build passed. Applied migration 0048 to the local preview.
- [x] Recover full-access tracking links previously saved to a verified account.

## Private tracking link expiry and replacement

- [x] Migration 0049 gives full-access tracking codes 30 days of validity and starts the same grace period for existing codes. Active holders can replace the code, immediately invalidating the previous one across the tracking, update, evidence, sharing and summary endpoints.
- [x] A retry with the same request key recovers a replacement after a lost response in the current tab. Intake retries cannot reissue the invalidated original code.
- [x] Twenty-six isolated backend tests, three Chrome tests, and the frontend build passed. Applied migration 0049 to the local preview.

## Verified-account tracking recovery

- [x] An active tracking holder can save the case to a verified account. That account can list its recent saved cases and recover a lost or expired link. Recovery replaces the previous code, and reporting remains available without signing in.
- [x] Fifteen isolated backend tests and four Chrome tests passed, including recovery after expiry, access denial for another account, and CSRF enforcement. The frontend build passed, and migration 0050 was applied to the local preview.
- [ ] Verify the operating partner's recovery procedure for cases that were never saved to an account.

## Delayed ambulance GPS

- [x] Citizen tracking distinguishes missing, recent, and stale location fixes. After 30 seconds without a new fix it keeps the last known position and timestamp, removes the route and ETA, and stops animated following. Only consented fixes from operational missions can appear.
- [x] Migration 0051 stores accuracy with the latest mission fix. Incident Detail shows a stale-GPS warning to dispatch. With fresh GPS, a road ETA is explicitly labeled as the estimate made at dispatch.
- [x] Thirteen isolated backend tests, four Chrome tests, and the frontend build passed. Applied migration 0051 to the local preview.
- [ ] Validate telemetry loss and reconnection on physical responder devices. Incident Desk now shows a scoped delay alert. Off-screen escalation and real-provider road ETA validation remain open.

## Dispatch follow-up for GPS delays

- [x] Add a scoped Incident Desk alert for ambulance missions travelling to the scene or transporting a patient when a previously shared GPS fix becomes stale. Show the ambulance, case link, and time of the last fix. Clear the alert after a fresh fix arrives.
- [x] Sixteen isolated PostgreSQL workflow tests and two Chrome tests passed, including cross-organization exclusion and queue clearance after reconnection. The frontend build passed and the localhost API was restarted.

## Road ETA from recent ambulance GPS

- [x] With a road provider configured, refresh the citizen-facing route from consented GPS on the way to the incident. Limit provider refreshes to once per mission every 15 seconds and keep the request outside the telemetry database transaction.
- [x] Keep the original dispatch estimate distinct. A live estimate expires with its source fix, is rejected after an incident pin change, and is suppressed during GPS loss. A straight-line fallback cannot provide a road ETA.
- [x] Thirteen backend tests, two Chrome tests, and the frontend build passed. Verified the provider path with a synthetic road response. The local preview keeps its straight-line setting.
- [ ] Verify an approved pilot road provider and operational map accuracy with physical devices.

## Receiving hospital in private tracking

- [x] Show hospital names only for accepted referrals with a current reservation, recorded arrivals, or confirmed handovers. An unanswered referral displays a pending state, and an expired reservation prompts dispatch reconfirmation.
- [x] Aggregate destinations across the latest referrals for each patient. Shared status links exclude hospital details. Private tracking excludes patient names, referral IDs, and clinical notes from this view.
- [x] Eleven isolated backend tests, four Chrome tests, and the frontend build passed. The local API was restarted.

## Dispatch updates to reporters

- [x] Incident Detail lets an authorized dispatcher publish an update explicitly to private tracking. Migration 0052 persists the message and grants the scoped operation. Retrying the same submission key saves only one message.
- [x] Private tracking shows the latest 20 published updates. Internal notes and audit payloads are excluded from publication, and status-only links exclude messages.
- [x] Fourteen isolated backend tests, two Chrome tests, and the frontend build passed. Applied migration 0052 to the local preview. No external messages were sent.

## Citizen incident summary PDF

- [x] Private tracking downloads a TERA summary with case reference, recorded outcome and category, location, UTC timestamps, response units that were recorded travelling, public milestones, confirmed hospital coordination, and published dispatch messages.
- [x] The citizen summary excludes raw narration, contact information, clinical notes, actor identifiers, and audio or transcript metadata. A status-only link cannot download it.
- [x] Twenty isolated backend tests, three Chrome tests, and the frontend build passed. Verified the generated PDF text and authorized download with synthetic data.
- [ ] Validate multilingual PDF rendering and pilot document-handling procedures.

## Verify a citizen summary PDF

- [x] Migration 0053 records the SHA-256 fingerprint of each issued citizen PDF. From private tracking, check a local file against the case's issued summaries without uploading its contents.
- [x] Five isolated backend tests, three Chrome tests, and the frontend build passed. Tests covered exact matches, altered bytes, cross-case verification, and status-only links. Applied migration 0053 to the local preview.

## Public information and Saathi routes

- [x] Add public routes for how reporting works, pilot partners, support, Saathi resources, privacy controls, and pilot use. Link all six from the homepage and from each information page.
- [x] The standalone Saathi page reuses the reviewed video library and approved offline guide download. Corrected the homepage description of dispatch so it ties assistance to staffed coverage and operator confirmation.
- [x] Two headless Chrome tests passed, including access at a 390px viewport, reviewed resource availability, and navigation. The frontend build passed.
- [ ] Obtain partner approval for the deployed privacy notice, terms, and support contact details.

## Direct account routes

- [x] Add direct registration, email verification, forgot-password, and reset-password pages. Registration carries the email into verification. Password recovery uses the dedicated endpoints, then returns the reporter to sign-in.
- [x] Registration distinguishes account creation from verification-email delivery. If mail delivery fails, the account can request a new verification code later.
- [x] Twenty isolated backend tests, four Chrome tests, and the frontend build passed. Tested with synthetic accounts and intercepted or non-delivering email.

## Citizen workspace and profile

- [x] Add dedicated citizen home, saved cases, and profile routes. Saved cases use the existing verified-account recovery flow. Anonymous emergency reporting is still available.
- [x] Add self-service name and optional phone updates. The profile API is scoped to the authenticated account and does not accept role or email changes.
- [x] Twenty-one isolated backend tests, three Chrome tests, and the frontend build passed. The local preview was restarted.
- [x] Add account-private emergency contacts and a consent-controlled self-reported health profile.

## Citizen emergency contacts and health profile

- [x] Verified citizen accounts can store up to five private emergency contacts and optional self-reported health details. Storing health details requires explicit consent, and citizens can remove them independently of contacts.
- [x] Migration 0054 stores this data separately from incident reports. It is excluded from routine account responses and never automatically sent to contacts or attached to an incident.
- [x] Twenty-two isolated backend tests, two Chrome tests, and the frontend build passed. Applied migration 0054 to the local preview.
- [ ] Validate pilot procedures for incident-specific contact sharing. Health-data sharing and clinically verified profile records remain open.

## Contact sharing for a saved case

- [x] From Saved cases, a verified citizen can explicitly share selected contacts with authorized dispatch staff for one incident, replace the selection, or withdraw it. Migration 0055 stores the case-specific snapshot.
- [x] Shared contacts are excluded from private tracking, status-only links, responder and hospital views, and incident PDFs. TERA does not contact anyone automatically.
- [x] Fifteen isolated backend tests, three Chrome tests, and the frontend build passed. Applied migration 0055 to the local preview.

## Category-specific pilot coverage

- [x] Migration 0056 lets administrators record approved emergency categories for each staffed pilot area. Intake records coverage for the submitted coordinates and category. The manual and voice reporting maps can check the selected category.
- [x] With `PILOT_DISPATCH_ENFORCED=true`, dispatch and reassignment require a verified incident and current coverage by the assigning organization's approved categories, staffed window, and radius. Reports outside coverage are still recorded for review.
- [x] Twenty-two isolated backend tests, five Chrome tests, and the frontend build passed. Applied migration 0056 to the local preview.
- [ ] Obtain pilot approval and configure categories before enabling runtime enforcement. The existing localhost preview remains in its regular development mode.

## Recurring staffed hours

- [x] Migration 0057 adds optional recurring weekly shifts within each approved operating date range and records the schedule's time zone. Overnight shifts are supported. Existing areas without shifts remain one continuous staffed window.
- [x] Category-aware intake coverage, dispatch, and reassignment use the same staffed-hours check. The open report map refreshes coverage every 30 seconds.
- [x] Twenty-two isolated backend tests, two Chrome tests, and the frontend build passed. Applied migration 0057 locally. The backend Dockerfile includes time-zone data.
- [ ] Confirm partner rosters and physical desk readiness. The enforced pilot now uses the operator desk check-in in addition to the schedule.

## Live dispatch desk check-in

- [x] Migration 0058 adds session-scoped desk check-in for verified operators. A visible workspace renews the lease every 30 seconds. Checkout, logout, or 90 seconds without renewal ends the desk's live status.
- [x] With pilot enforcement enabled, the organization's coverage and assignment checks now require at least one live desk in addition to scheduled area and category approval.
- [x] Thirty-three backend tests, three Chrome tests, and the frontend build passed. Applied migration 0058 to the local preview. Pilot enforcement remains off in the preview pending partner configuration.

## Organization operating approval

- [x] Migration 0059 adds independent administrator approval and suspension. Approval records the operating policy, readiness evidence, escalation contact, and fallback procedure.
- [x] Public coverage requires a current operating approval as well as an active area. Changes to area settings, categories, or staffing invalidate the approval until the new configuration is reviewed. Suspension preserves the service-area configuration.
- [x] Twenty-four isolated backend tests, three Chrome tests, and the frontend build passed. Applied migration 0059 locally without approving any partners.

## Pilot receiving hospitals

- [x] Migration 0060 records the approved receiving hospitals for each pilot organization. An administrator changes the selection in Resources, and a changed list requires fresh operating approval.
- [x] With pilot enforcement enabled, hospital recommendations and new referrals are restricted to the organization's current approved receiving list. Citizens cannot preassign a hospital at intake in that mode.
- [x] Thirty-one isolated backend tests, four Chrome tests, and the frontend build passed. Applied migration 0060 locally without linking any real pilot hospitals.
- [ ] Verify the actual receiving agreements, escalation routes, and bed availability with pilot partners.

## Integrated local regression

- [x] All 205 backend tests passed with isolated PostgreSQL, Redis, and recording storage. All nine frontend unit tests and the production build passed.
- [x] In the broader Chrome run, 44 scenarios passed. The remaining lifecycle scenario and the opt-in Google Maps outage scenario then passed in separate isolated runs. The map test used a synthetic key and intercepted provider requests.
- [x] Operators, administrators, and analysts retain access to the control room. Responders and hospital staff open the scoped incident register without requesting the control room fleet endpoint.
- [x] The browser lifecycle covered citizen reporting, operator verification, patient-linked dispatch, offline responder acknowledgement and replay, referral and bed reservation, arrival and handover, closure, and tracking after reload.
- [ ] Repeat applicable acceptance tests against deployed staging, restricted provider credentials, representative physical devices, and approved partner procedures.

## Multiple active units

- [x] Active unit cards show separate statuses and target their own mission for cancellation and reassignment. The patient referral panel stays available while the incident is in handover.
- [x] Passed both the original lifecycle and the opt-in two-unit lifecycle in Chrome on one freshly migrated, isolated database. Both hospitals saw their own referral and confirmed independent arrival and handover before final closure.
- [x] Ten targeted backend workflow and GPS tests passed. The frontend production build passed.

## Patient and referral visibility across portals

- [x] Incident detail, patient and triage views, and the referral queue select the assigned crew's patients and the receiving hospital's referrals. Facility-specific hospital accounts remain limited to their designated hospital.
- [x] Incident history, PDF event history, REST notifications, and WebSocket replay share the same patient, referral, and mission event filtering.
- [x] The two-crew Chrome drill opened the shared incident as both responders and both hospital coordinators. Each saw their own patient's record, triage entry, referral, and notification. The browser also verified that each responder's incident detail showed their own ambulance. The original single-crew lifecycle passed in the same run.
- [x] All 205 backend tests passed before the final adjustment to let receiving hospitals receive their referred crew's mission events. Both Chrome lifecycle drills passed again with additional assertions for the final mission-event filter.

## Background worker monitoring

- [x] Reservation and responder email workers publish a service-level heartbeat after a successful or failed polling cycle. Heartbeats expire after 90 seconds. The admin System page refreshes every 15 seconds and also identifies disabled email processing and unavailable monitoring.
- [x] The Compose notification worker receives the same Redis URL as the backend. Monitoring write failures leave job processing intact.
- [x] Twenty-one isolated backend tests, six Chrome portal checks, and the frontend build passed. Chrome checked the System page against both running worker processes. The monitoring drill processed synthetic data and sent no email.
- [ ] Verify worker orchestration, external alert routing, and recovery in deployed staging.

## Dependency readiness and monitoring

- [x] The readiness endpoint checks PostgreSQL, Redis, the local recordings volume, and the private bucket when configured. It returns HTTP 503 with a dependency status when a check fails and keeps connection details out of the response.
- [x] Local-volume mode skips object-store calls. Audio and evidence share the configured object-store client. Admin System displays readiness and storage status, and Compose checks readiness before starting dependent services.
- [x] Metrics return HTTP 503 when the database counters cannot be collected. The response omits unavailable counts.
- [x] All 208 backend tests, six Chrome portal checks, the production frontend build, and the Compose file parse passed. Object-store failure and recovery checks used a test substitute.
- [ ] Run the Compose startup and failure drill with the staging storage credentials. The local Podman VM stopped after startup and its API socket refused the connection.

## Ambiguous safe count in voice review

- [x] When a transcript reports a number of people as “self,” the review shows that number as a possible safe count. Confirmation re-extracts the corrected text and calculates the people needing assistance. “Self-transported” remains separate from confirmed safe.
- [x] Simulated provider output that guessed a safe count was cleared until the transcript contained explicit confirmation. Forty-five targeted backend tests, four Chrome checks, and the frontend build passed.
- [x] Chrome sent the user's example through the real local extraction and submission APIs using typed transcript recovery. The operator API returned 20 total, 10 confirmed safe, and 10 needing assistance.
- [ ] Verify live microphone transcription and the configured speech provider with representative accents, languages, and background noise.

## Recorded audio with local Whisper

- [x] Capture synthetic audio through Chrome's microphone and MediaRecorder pipeline, upload it to the real API, transcribe it with the installed Whisper model, and calculate counts in the review form.
- [x] Two distinct English recordings passed the full flow. Maple Bridge produced 20 involved, 10 safe, and 10 needing assistance. Oak Street produced 16 involved, three safe, and 13 needing assistance. Both drafts survived reload and the operator API returned the attached recording, original transcript, duration, and counts.
- [x] Persist the measured recording duration when the speech provider reports it. Forty-five targeted backend tests and both Chrome recordings passed. The isolated preview is running the local model.
- [ ] Check physical microphones, additional languages and accents, noisy recordings, and the deployment provider.

## Exact pins during map outages

- [x] After a satellite tile error or timeout, switch to the street layer without clearing the selected pin. If street tiles are unavailable, keep the map controls and coordinate entry available.
- [x] Voice review accepts an optional coordinate pair and rejects incomplete or out-of-range coordinates before submission.
- [x] Two map-provider fallback checks and five recorded-audio and typed-recovery checks passed in Chrome. Both recorded-audio cases persisted the clicked pin and calculated assistance count through the real API. A separate check verified direct coordinate entry. The frontend build passed.
- [ ] Verify authorized Google imagery and physical phone GPS during the pilot drill.

## Staff dashboard updates during WebSocket outages

- [x] Fall back to refreshing active workspace data every five seconds when the WebSocket fails or times out. Keep reconnecting with bounded backoff and preserve the event replay cursor.
- [x] Both realtime checks and both incident lifecycle drills passed in Chrome on the isolated preview. New reports reached the already-open register during a simulated socket outage. Live updates resumed after reconnecting. The frontend build passed.

## Native background location

- [x] Add opt-in location sharing for one active responder mission, including device permission prompts, a visible Android service notification and iOS indicator, and a stop control.
- [x] Store the mission grant and expiring responder token securely on the device. Stop sharing on sign-out, confirmed mission completion, or server rejection. Skip stale fixes rather than sending them after reconnection.
- [x] Mobile TypeScript and Expo exports passed for Android and iOS. Expo config inspection confirmed iOS background mode and Android background-location and foreground-service permissions.
- [ ] Verify background delivery, permission denial and revocation, screen lock, expiry, and stop behavior on physical Android and iOS devices. Native execution remains unverified on this host, which has Apple Command Line Tools and no Android SDK.

## Native responder push delivery

- [x] Migration 0061 adds a native-only opt-in device registration and extends the transactional responder outbox to push. Explicit native sign-out removes that session's device registration. Push is off by default and unavailable in demo mode.
- [x] Reuse leased delivery and retry handling for generic Expo push alerts. The worker checks provider receipts separately from accepted submission tickets. Alerts contain no incident, patient, or location data.
- [x] Twenty isolated backend tests passed on a freshly migrated database. Android and iOS JavaScript exports, the mobile TypeScript check, and the web build passed. Provider calls used a test substitute.
- [x] The full backend regression passed all 214 tests. All six Chrome portal checks passed after updating the isolated preview to migration 0061.
- [ ] Validate approved Expo project, APNs and FCM credentials, native builds, token rotation, and delivery while the phone is locked. Production SMS and escalation channels remain open.

## Service complaint management

- [x] Migration 0062 adds citizen-owned complaint submission and history, optional linkage to a saved case, safe retries, and an administrator review queue.
- [x] Administrators can start review and publish a resolution to the submitting citizen. The workflow records status changes in the audit log and does not send external messages.
- [x] Thirty-one targeted backend tests, the Chrome complaint lifecycle, and the frontend build passed on isolated data. Browser verification covered submission, review, resolution, and visibility after reload.

## Backup monitoring and recovery

- [x] The validated backup runner can publish an atomic status marker alongside its separate private archive directory. The admin System page shows the latest attempt and previous successful timestamp. Compose mounts only the status directory.
- [x] A real PostgreSQL dump of the isolated preview succeeded. A second dump against a nonexistent test database failed, retained the first archive, and recorded failure. A fresh isolated restore recovered revision 0062, test incidents, a resolved complaint, and the push registration schema.
- [x] Chrome verified the failed attempt and previous successful date on the System page. The full backend regression passed all 216 tests.
- [ ] Verify scheduled backup and restoration with the actual staging stack and object store.

## Staff route loading and research bundle isolation

- [x] Load the operations and administration modules on demand. The normal production build omits the research studio bundle, and an explicit demo build includes it.
- [x] Measured the main built JavaScript chunk dropping from 712.94 kB to 538.55 kB minified, from 202.96 kB to 164.34 kB gzip. Both measurements are local Vite build outputs. These are not browser timing or Lighthouse scores.
- [x] Both builds and all six Chrome portal checks passed on the final code. The earlier combined run showed a transient analyst loading timeout. A separate complaint assertion was corrected to select its own record on repeated runs.
- [x] Both single- and two-crew lifecycle scenarios passed after the staff route split. The first rerun reached the existing login-rate limit from earlier synthetic activity; the successful rerun used a separate isolated Redis index.

## Role-specific workspaces and fleet service

- [x] Use one workspace entry for sign-in, onboarding, and saved links. Citizens open their workspace, responders open Field Missions, hospital coordinators open Hospital Network, and analysts open Insights. Operators and administrators open Incident Desk. Staff retain an explicit Incident Register route.
- [x] Scope operator and analyst fleet reads to their organization. Administrator service controls accept an audit reason and refuse to remove a vehicle with an active mission. Completed and cancelled missions no longer block maintenance.
- [x] A service status change clears an open shift's availability and readiness. Returning a vehicle to service requires the crew to confirm readiness again before assignment. The readiness and service changes share vehicle locking.
- [x] Eighteen targeted backend tests, six role portal checks, both dispatch lifecycles, and the frontend build passed. The feature matrix documents each role's primary handoff and recovery checks.
- [x] A separate Chrome drill registered an isolated vehicle, recorded its removal and return to service, and confirmed the final state after reload. The first attempt timed out on the organization label; the corrected test scopes the selector to the ambulance form.

## Release verification

- [x] Verify fresh local configuration generation and overwrite protection. Start an isolated preview and sign in as all six roles.
- [x] Keep private tracking codes out of application access logs and keep incident coordinates with the configured road provider. Verify secure cookies and incident access on a local TLS listener in production mode.
- [x] Return a retryable error when configured private object storage fails. Verify older local data remains addressable and failed uploads have no database record.
- [x] Repeat the backend suite, browser workflows, frontend build and component tests, and mobile checks. Restore the completed browser cases into a second PostgreSQL database.
- [x] Wire the single-crew and two-crew scenarios, mobile bundles, and the disposable Compose deployment and recovery drill into CI.
- [ ] Execute the Compose drill on a working container host and complete staging and pilot checks. See [production readiness](docs/PRODUCTION_READINESS.md#staging-and-pilot-acceptance).
