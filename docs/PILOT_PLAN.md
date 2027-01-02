# TERA 30-Day Field Pilot Deployment Plan

Candidate districts include Tirupati, Chittoor, and Bengaluru Urban. Confirm one service area and its operating authority before scheduling the pilot. Start with one staffed desk, one or two ambulances, one receiving emergency department, and an agreed alternate destination.

---

## 1. Pilot measurements

- Record the time from report receipt to human acceptance, crew acknowledgement, scene arrival, hospital acceptance and patient handover. The operating partner sets thresholds for the pilot scope and documents exclusions.
- Reconcile each acknowledgement with a persisted report. Record retry duplicates, missed alerts, cross-desk handoffs, fallback activation time, and the outcome when a desk, provider or receiving facility is unavailable.
- Test recording and typed fallback with representative speakers and background noise. Start with English and the local languages the clinical and language reviewers have approved. Measure what users can complete with weak signal, with denied permissions, and with accessibility tools.

---

## 2. 30-Day Phased Rollout Schedule

```
Week 1: Infrastructure & Training ──► Week 2: Shadow Dispatch ──► Week 3: Supervised Trial if Approved ──► Week 4: Evaluation & Audit
```

### Week 1: Infrastructure Provisioning & Training Drills (Days 1–7)
- **Day 1–2:** Cloud/on-premise deployment of TERA cluster (PostgreSQL with read replica, Redis, MinIO/S3, Nginx proxy, SSL certificates).
- **Day 3–4:** Onboard one receiving emergency department and identify the clinician responsible for referral acknowledgement.
- **Day 5–6:** Register one or two ambulances and verify each crew’s phone, actual equipment, and GPS device.
- **Day 7:** Simulated disaster drill: Mock mass-casualty pileup (10 casualties) to test START triage, live GPS streaming, and hospital bypass (diversion).

### Week 2: Shadow Dispatch Operations (Days 8–14)
- Run TERA alongside the partner’s established dispatch process after the partner approves what can be recorded and shared. Use synthetic shadow cases until that approval is in place.
- Compare road ETA and resource recommendations to actual partner observations. Record any route, facility, or entry point the partner rejects.
- Drill a missed acknowledgement, an operator shift handoff, a declined crew assignment, and a hospital diversion. Confirm how police jurisdiction is checked and how the control room acknowledges a test handoff.

### Week 3: Supervised Trial if Approved (Days 15–21)
- Continue shadow dispatch until the partner signs off on drills, access controls, handover, connectivity loss, and recovery. Keep dispatch authority with the partner’s existing control desk.
- Responders stream live GPS telemetry (`/missions/{id}/telemetry`) to citizens and control room.
- The receiving team acknowledges the referral, checks patient-specific capacity, and confirms handover. Exercise the approved alternate destination when the first facility declines or its reservation expires.
- Verify that family updates go only to selected recipients and that staff can use the agreed patient identification and safeguarding process when a reporter is a bystander.

### Week 4: Performance Evaluation & Governance Review (Days 22–30)
- Extract automated SLA audit reports (`GET /analytics/export/csv`).
- Calculate p50, p90, and p95 response times.
- Hotspot density analysis: Review high-risk accident black spots with highway police.
- Submit Comprehensive Pilot Assessment Dossier to State Health Authority for district-wide expansion.

---

## 3. Personnel & Resource Allocation

| Role | Headcount | Responsibilities | Tools Used |
| :--- | :--- | :--- | :--- |
| **Control Room Operator** | 4 (2 shifts) | Call intake, speech transcription review, ambulance dispatch, hoax filtering | TERA Operator Queue, Dispatch Intelligence |
| **Ambulance Pilot / Responder** | 30 (15 units) | Vehicle telemetry, GPS turn-by-turn navigation, patient START triage, vitals logging | TERA Responder PWA, 112 Navigation |
| **Hospital Triage Officer** | 8 (4 hospitals) | Bed capacity updates, diversion mode toggle, incoming referral acceptance | TERA Hospital Operations Dashboard |
| **Field Tech Engineer** | 2 | Mobile network connectivity, GPS calibration, server telemetry monitoring | Grafana, Prometheus, Redis CLI, Sentry |

---

## 4. Safety Fail-Safes & Reversion Protocol

1. Agree on working voice or radio channels for each crew, dispatch desk, hospital and control room. Record who assumes ownership when a case or handoff goes unacknowledged.
2. Agree on when to suspend TERA intake or assignments and follow the established dispatch procedure. Rehearse the decision with a missed alert, lost connectivity, a failed restoration, and unavailable coverage.
3. Record the approved data access and retention rules for recordings, patient records, contacts, location and audit history. Validate the rules on the actual deployment. The platform and privacy leads sign off on the evidence before using real case data.


## 5. Release acceptance record

Complete one record per service area and deployment before enabling dispatch. The operating lead records the people, decisions, and evidence references in the partner's restricted workspace. Use synthetic reports for pre-launch drills.

| Sign-off | Evidence to record |
| --- | --- |
| Operating lead | Written authority, coverage map, supported categories and hours, targets for acknowledgement and crew assignment, on-duty and backup supervisors, and who can suspend intake. |
| Dispatch and fleet leads | Primary and alternate fleet duty contacts, vehicles and equipment, verified pickup entrances, and the agreed procedure when nobody acknowledges, no crew is available, or the desk loses connectivity. |
| Hospital leads | Primary and alternate receiving departments with verified capabilities, current capacity procedures, duty contacts, and referral, diversion and handover acknowledgement targets. |
| Platform lead | Release and migration revision, worker monitoring, alert routing, provider delivery on signed physical devices, staging load results, independent communications fallback, and a timed restoration of records and private evidence. |
| Clinical, privacy and security leads | Approved languages and guidance, access and retention rules, device and accessibility checks, and any unresolved findings and their disposition. |
| Agency leads, for each additional service | Jurisdiction, duty desk, handoff agreement and a drill with an acknowledgement from the receiving agency. |

Record the observed timestamps, responsible person, fallback outcome and pass/fail decision for these drills:

- **Normal response:** Submit a synthetic report, acknowledge it as a named operator, dispatch a crew, confirm pickup, transfer to the receiving team and close the case. Reconcile each milestone with the case record.
- **Landmark only:** Deny GPS permission and submit a supported case. Confirm the desk can establish coverage from the landmark. If the central triage mailbox is enabled, leave the case unclaimed for the acknowledgement interval and confirm a human takes over after the alert. Exercise the rejection path with the mailbox disabled.
- **No crew and shift loss:** Decline the only assignment and take the primary desk offline. Confirm the outstanding case remains visible, call the agreed alternate, and record who accepts. Confirm the public tracker never shows an accepted crew until a crew accepts.
- **Hospital diversion:** Expire or cancel the original reservation during a synthetic transport. Confirm dispatch and the crew use the agreed alternate and the receiving team confirms handover for each patient.
- **Connectivity and provider failure:** Lose the response to an SOS submission, recover its receipt, then cut off web access entirely and exercise the independent channel. Test alert receipt with devices locked and test a failed push or email delivery.
- **Recovery and peak load:** Restore the database and private evidence into an isolated environment, verify case and attachment access, and exercise the agreed load with the worker, polling and realtime delivery active.

The pilot lead records the release decision and owner for each failed drill. Keep real intake closed until the designated operating, clinical, privacy, security and platform leads approve the evidence.

## 6. Onboard the first dispatch partners

1. In **People & access**, invite the dispatch operators and ambulance responders into the control organization. Create the hospital organizations and invite the receiving staff. Have each person accept the invitation and verify access on their assigned device.
2. In **Resources**, register the verified ambulances with the controlling organization. Register the participating hospitals, emergency entrances, receiving departments and capacities. Select approved receiving hospitals for the pilot area. Include the alternate facility in the drill.
3. Define the covered categories, hours and geographic area. Record the duty contacts and independent phone or radio procedure. Complete the release acceptance record and have the operating authority approve the reviewed pilot configuration.
4. Have the operator start desk duty and each crew start its responder shift and confirm readiness. Run a synthetic report through ownership, dispatch, crew acknowledgement, transport, hospital handover and closure. Repeat it with crew decline and hospital diversion.
5. If no internal unit can take the case, contact the agreed external desk. Under **Dispatch ownership → External response**, record the partner and contact channel. Record acceptance when the partner provides a reference or duty staff name. The TERA case owner still follows up. Record the confirmed outcome or stand-down and keep all linked TERA patients, missions, and referrals accountable. Set `EXTERNAL_RESPONSE_FOLLOWUP_MINUTES` with the operating partner to surface overdue external updates.
6. Enable supervised live intake only on the agreed deployment after the partner signs off on the drill evidence and staffing. Keep the partner's independent channel available during the pilot.

## 7. Simulate an audible police station alert

Use a disposable development server and a PostgreSQL database ending in `_test`. Set `TESTING=true` and `POLICE_ALERT_DRILL_ENABLED=true` on the backend. Keep the public intake, pilot-dispatch and police gateway flags and credentials disabled. For Compose, set `POSTGRES_DB` to the same test database name as `DATABASE_URL` and start the stack under a separate project name with fresh volumes. Configure two fictional `POLICE_STATIONS` entries in the synthetic dispatch organization with overlapping coverage. Use placeholder phone numbers. The drill makes no outbound calls or push requests. For a physical phone on the same trusted private network, bind the Compose frontend to the computer’s private LAN address with `APP_BIND_IP` and use that address in `PUBLIC_URL` and `CORS_ORIGINS`. Keep the normal stack on loopback and use unique credentials on the drill stack.

1. On the receiving device, sign in with the isolated test administrator. Open `/app/police-alert-drill`, select the nearest fictional station and tap **Enable alert sound**. Keep that page in the foreground with the device audible.
2. In the citizen portal, submit a fictional road collision with a pin inside the station coverage. In the operator portal, verify it. The same transaction queues a drill alert for the closest covering station in the dispatch organization.
3. The station page polls for alerts and plays a short siren-style signal for each new pending batch. Select **Accept drill response**, then **Mark drill unit en route**. In the operator's **Police coordination** panel, confirm both updates. Check that the other station has no alert.
4. To exercise missed acknowledgement, leave a second drill unanswered. After the acknowledgement interval, check **Dispatch follow-up** and the second covering station’s receiver. The first station to accept takes the drill response.

Actual locked-screen and background delivery still requires an enrolled native app or an approved police alert gateway, station duty assignments, and verification on the partner's phones.
