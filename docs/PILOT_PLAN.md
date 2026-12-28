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

