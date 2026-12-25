from datetime import datetime, timedelta, timezone

from app.db import SessionLocal
from app.models import Mission
from conftest import dispatch, report, verify


def approve_pilot(admin, area_path):
    area = admin.get(area_path).json()
    path = area_path.replace("/pilot-area", "/pilot-approval")
    result = admin.put(path, json={
        "approval_revision": area["approval_revision"], "policy_reference": "Synthetic pilot procedure",
        "readiness_note": "Synthetic checks completed.", "escalation_contact": "Fixture supervisor",
        "fallback_procedure": "Use the existing approved fallback procedure.",
    })
    assert result.status_code == 200, result.text
    return result.json()


def test_public_tracking_and_gps_cannot_advance_mission(client, staff, authenticated):
    operator = authenticated("operator")
    responder = authenticated("responder")
    incident_id, code = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)

    assert client.post(f"/api/v1/public/track/{code}/advance").status_code == 404
    assert responder.post(f"/api/v1/missions/{mission_id}/advance").status_code == 404
    assert operator.post("/api/v1/optimization/demo-simulation/load").status_code == 404

    response = responder.post(
        f"/api/v1/missions/{mission_id}/telemetry",
        json={"latitude": 13.63, "longitude": 79.41, "consent": True},
    )
    assert response.status_code == 200, response.text
    assert response.json()["mission_status"] == "assigned"


def test_overdue_crew_alert_clears_after_idempotent_acknowledgement(client, staff, authenticated):
    operator = authenticated("operator")
    responder = authenticated("responder")
    outsider = authenticated("outsider")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    with SessionLocal() as db:
        db.get(Mission, mission_id).dispatched_at = datetime.now(timezone.utc) - timedelta(hours=2)
        db.commit()

    alerts = "/api/v1/operations/acknowledgements"
    assert outsider.get(alerts).json() == []
    assert operator.get(alerts).json()[0]["incident_id"] == incident_id

    progress = f"/api/v1/missions/{mission_id}/progress"
    update = {"status": "acknowledged", "expected_status": "assigned"}
    assert responder.post(progress, json=update).status_code == 200
    assert responder.post(progress, json=update).status_code == 200
    assert operator.get(alerts).json() == []
    assert responder.post(progress, json={"status": "en_route", "expected_status": "acknowledged"}).status_code == 200
    assert responder.post(progress, json=update).status_code == 409


def test_closure_requires_every_registered_patient_handover(client, staff, authenticated):
    from app.models import Incident, Patient

    operator = authenticated("operator")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    with SessionLocal() as db:
        db.get(Incident, incident_id).status = "handover"
        db.get(Mission, mission_id).status = "completed"
        patient = Patient(incident_id=incident_id, arrival_status="pending")
        db.add(patient)
        db.commit()
        patient_id = patient.id

    close = f"/api/v1/incidents/{incident_id}/close"
    status = f"/api/v1/incidents/{incident_id}/status"
    assert operator.post(close, json={"text": "Handover confirmed"}).status_code == 409
    assert operator.post(status, json={"status": "closed"}).status_code == 409

    with SessionLocal() as db:
        db.get(Patient, patient_id).arrival_status = "handed_over"
        db.commit()
    assert operator.post(close, json={"text": "Handover confirmed"}).status_code == 200


def test_dispatch_assigns_registered_patients_and_respects_capacity(client, staff, authenticated):
    from app.models import Ambulance, Patient

    operator = authenticated("operator")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    assert operator.get(f"/api/v1/incidents/{incident_id}/patients").json() == []
    with SessionLocal() as db:
        db.get(Ambulance, staff["ambulance"]).patient_capacity = 1
        first = Patient(incident_id=incident_id, name="First")
        second = Patient(incident_id=incident_id, name="Second")
        db.add_all([first, second])
        db.commit()
        first_id, second_id = first.id, second.id

    route = f"/api/v1/incidents/{incident_id}/dispatch"
    resource = {"ambulance_id": staff["ambulance"], "responder_id": staff["responder"]}
    assert operator.post(route, json={**resource, "patient_ids": [first_id, second_id]}).status_code == 409
    response = operator.post(route, json={**resource, "patient_ids": [first_id]})
    assert response.status_code == 201, response.text
    assert response.json()["assigned_patient_ids"] == [first_id]
    patients = operator.get(f"/api/v1/incidents/{incident_id}/patients").json()
    assert {p["id"]: p["mission_id"] for p in patients} == {
        first_id: response.json()["id"], second_id: None,
    }


def test_foreign_hospital_filter_cannot_expand_incident_scope(client, staff, authenticated):
    operator = authenticated("operator")
    incident_id, _ = report(client, hospital_id=staff["hospital_id"])
    verify(operator, incident_id)
    outsider = authenticated("outsider")
    responder = authenticated("responder")
    path = f"/api/v1/incidents?hospital_id={staff['hospital_id']}"
    for account in (outsider, responder):
        result = account.get(path)
        assert result.status_code == 200, result.text
        assert result.json()["total"] == 0


def test_pilot_coverage_requires_active_staffed_window(client, staff, authenticated):
    admin = authenticated("admin")
    operator = authenticated("operator")
    current = datetime.now(timezone.utc)
    settings = {
        "latitude": 13.63, "longitude": 79.41, "radius_km": 3,
        "staffed_from": (current - timedelta(hours=1)).isoformat(),
        "staffed_until": (current + timedelta(hours=1)).isoformat(),
        "active": True, "approval_reference": "Isolated pilot drill", "supported_categories": ["medical"],
    }
    config = f"/api/v1/organizations/{staff['organization']}/pilot-area"
    coverage = "/api/v1/public/coverage?latitude=13.63&longitude=79.41"
    assert client.get(coverage).json() == {"covered": False, "organizations": []}
    assert operator.get(config).status_code == 403
    assert operator.put(config, json=settings).status_code == 403
    assert admin.get(config).json() is None
    assert admin.put(config, json=settings).status_code == 200
    approve_pilot(admin, config)
    saved = admin.get(config).json()
    assert saved["approval_reference"] == settings["approval_reference"]
    assert saved["radius_km"] == settings["radius_km"]
    assert client.get(coverage).json()["covered"] is True
    covered_report, _ = report(client, latitude=13.63, longitude=79.41)
    outside_report, _ = report(client, latitude=14, longitude=80)
    unknown_report, _ = report(client)

    assert client.get("/api/v1/public/coverage?latitude=14&longitude=80").json()["covered"] is False
    assert admin.put(config, json={**settings, "active": False}).status_code == 200
    assert client.get(coverage).json()["covered"] is False
    for incident_id, expected in ((covered_report, "covered"), (outside_report, "outside"),
                                  (unknown_report, "location_unknown")):
        assert admin.get(f"/api/v1/incidents/{incident_id}").json()["intake_coverage"] == expected
    assert admin.put(config, json={
        **settings, "staffed_until": (current - timedelta(minutes=1)).isoformat(),
    }).status_code == 200
    assert client.get(coverage).json()["covered"] is False


def test_responder_can_decline_own_unacknowledged_assignment(client, staff, authenticated):
    operator = authenticated("operator")
    responder = authenticated("responder")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    reply = responder.post(f"/api/v1/missions/{mission_id}/cancel", json={"reason": "Vehicle unavailable"})
    assert reply.status_code == 200, reply.text
    assert reply.json()["incident_status"] == "verified"
    new_mission = dispatch(operator, incident_id, staff)
    assert new_mission != mission_id
    detail = f"/api/v1/incidents/{incident_id}"
    history = operator.get(detail).json()["dispatch_history"]
    assert [entry["id"] for entry in history] == [new_mission, mission_id]
    assert history[1]["cancel_reason"] == "Vehicle unavailable"
    assert responder.get(detail).json()["dispatch_history"] == []
    acknowledged = responder.post(f"/api/v1/missions/{new_mission}/progress", json={"status": "acknowledged"})
    assert acknowledged.status_code == 200, acknowledged.text
    reply = responder.post(f"/api/v1/missions/{new_mission}/cancel", json={"reason": "Vehicle unavailable"})
    assert reply.status_code == 409


def test_tracking_distinguishes_assignment_acceptance_and_travel(client, staff, authenticated):
    operator, responder = authenticated("operator"), authenticated("responder")
    incident_id, code = report(client)
    verify(operator, incident_id)
    mission = dispatch(operator, incident_id, staff)
    tracking = f"/api/v1/public/track/{code}"
    progress = f"/api/v1/missions/{mission}/progress"

    def snapshot():
        data = client.get(tracking).json()
        return data, [event["kind"] for event in data["timeline"]]

    data, events = snapshot()
    assert "mission.assigned" in events and "mission.acknowledged" not in events
    assert data["responder"] is None and data["eta_label"] is None
    assert responder.post(progress, json={"status": "acknowledged"}).status_code == 200
    data, events = snapshot()
    assert "mission.acknowledged" in events and "mission.en_route" not in events
    assert data["responder"] is None
    assert responder.post(progress, json={"status": "en_route"}).status_code == 200
    data, events = snapshot()
    assert "mission.en_route" in events and data["responder"] is not None


def test_citizen_cancellation_requires_dispatch_review(client, staff, authenticated):
    operator = authenticated("operator")
    incident_id, code = report(client)
    verify(operator, incident_id)
    mission = dispatch(operator, incident_id, staff)
    path = f"/api/v1/public/track/{code}"
    review = f"/api/v1/incidents/{incident_id}/cancellation-review"
    reason = "Private caller cancellation reason"
    for _ in range(2):
        assert client.post(path + "/cancellation-request", json={"text": reason}).status_code == 200
    data = client.get(path).json()
    assert data["status"] == "dispatched"
    assert [event["kind"] for event in data["timeline"]].count("incident.cancellation_requested") == 1
    assert reason not in str(data)

    queue = "/api/v1/incidents?pending_cancellation=true"
    assert [entry["id"] for entry in operator.get(queue).json()["items"]] == [incident_id]
    assert authenticated("outsider").get(queue).json()["total"] == 0
    assert authenticated("responder").get(queue).status_code == 403

    decision = {"decision": "accept", "reason": "Caller confirmed no response is needed"}
    assert operator.post(review, json=decision).status_code == 409
    assert operator.post(f"/api/v1/missions/{mission}/cancel", json={"reason": "Unit released by dispatch"}).status_code == 200
    accepted = operator.post(review, json=decision)
    assert accepted.status_code == 200, accepted.text
    assert operator.get(queue).json()["total"] == 0
    data = client.get(path).json()
    assert data["status"] == "rejected"
    assert "incident.cancellation_accepted" in [event["kind"] for event in data["timeline"]]
    assert client.post(path + "/cancellation-request", json={"text": reason}).status_code == 409


def test_queued_mission_progress_replays_a_durable_receipt(client, staff, authenticated):
    from uuid import uuid4

    operator, responder = authenticated("operator"), authenticated("responder")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    path = f"/api/v1/missions/{mission_id}/progress"
    acceptance = {"status": "acknowledged", "expected_status": "assigned", "client_update_id": str(uuid4())}
    travel = {"status": "en_route", "expected_status": "acknowledged", "client_update_id": str(uuid4())}

    assert responder.post(path, json=travel).status_code == 409
    assert operator.post(path, json=acceptance).status_code == 403
    applied = responder.post(path, json=acceptance)
    assert applied.status_code == 200
    receipt = applied.json()["update_receipt"]
    assert receipt["client_update_id"] == acceptance["client_update_id"]
    assert receipt["applied_status"] == "acknowledged"
    assert responder.post(path, json=travel).status_code == 200

    replay = responder.post(path, json=acceptance)
    assert replay.status_code == 200
    assert replay.json()["status"] == "en_route"
    assert replay.json()["update_receipt"] == receipt
    assert responder.post(path, json={**acceptance, "client_update_id": str(uuid4())}).status_code == 409
    assert responder.post(path, json={**travel, "client_update_id": acceptance["client_update_id"]}).status_code == 409
    assert responder.post(path, json={**travel, "status": "completed"}).status_code == 422


def test_pilot_dispatch_requires_a_verified_case_and_current_category_coverage(client, staff, authenticated, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings(), "pilot_dispatch_enforced", True)
    operator, admin = authenticated("operator"), authenticated("admin")
    current = datetime.now(timezone.utc)
    path = f"/api/v1/organizations/{staff['organization']}/pilot-area"
    area = {
        "latitude": 13.63, "longitude": 79.41, "radius_km": 10, "active": True,
        "staffed_from": (current - timedelta(hours=1)).isoformat(),
        "staffed_until": (current + timedelta(hours=1)).isoformat(),
        "approval_reference": "Synthetic approval", "supported_categories": ["fire"],
    }
    assert admin.put(path, json=area).status_code == 200
    approve_pilot(admin, path)
    url = "/api/v1/public/coverage?latitude=13.63&longitude=79.41"
    assert client.get(url + "&category=fire").json()["covered"] is False
    assert operator.post("/api/v1/operations/desk-duty", json={"action": "start"}).status_code == 200
    assert client.get(url + "&category=fire").json()["covered"] is True
    assert client.get(url + "&category=medical").json()["covered"] is False

    incident_id, _ = report(client, latitude=13.63, longitude=79.41)
    case = f"/api/v1/incidents/{incident_id}"
    assert operator.get(case).json()["intake_coverage"] == "outside"
    assignment = {"ambulance_id": staff["ambulance"], "responder_id": staff["responder"]}
    unverified = operator.post(case + "/dispatch", json=assignment)
    assert unverified.status_code == 409 and "Verify the incident" in unverified.text
    verify(operator, incident_id)
    assert operator.post(case + "/dispatch", json=assignment).status_code == 409
    assert admin.put(path, json={**area, "supported_categories": ["medical"], "active": False}).status_code == 200
    assert operator.post(case + "/dispatch", json=assignment).status_code == 409

    assert admin.put(path, json={**area, "supported_categories": ["medical"]}).status_code == 200
    unapproved = operator.post(case + "/dispatch", json=assignment)
    assert unapproved.status_code == 409 and "needs operating approval" in unapproved.text
    approve_pilot(admin, path)
    dispatch(operator, incident_id, staff)
    assert operator.get(case).json()["intake_coverage"] == "outside"


def test_recurring_pilot_staffing_respects_local_overnight_boundaries(client, staff, authenticated, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings(), "pilot_dispatch_enforced", True)
    current = datetime(2026, 12, 21, 16, 29, tzinfo=timezone.utc)
    monkeypatch.setattr("app.workflow.now", lambda: current)
    admin, operator = authenticated("admin"), authenticated("operator")
    area = {
        "latitude": 13.63, "longitude": 79.41, "radius_km": 10,
        "active": True, "approval_reference": "Synthetic overnight pilot",
        "staffed_from": "2026-12-20T00:00:00Z", "staffed_until": "2026-12-28T00:00:00Z",
        "supported_categories": ["medical"], "staffing_timezone": "Asia/Kolkata",
        "weekly_staffing": [{"weekday": 0, "start": "22:00", "end": "06:00"}],
    }
    area_path = f"/api/v1/organizations/{staff['organization']}/pilot-area"
    assert admin.put(area_path, json={**area, "staffing_timezone": "Invalid/Zone"}).status_code == 422
    assert admin.put(area_path, json={**area, "staffing_timezone": None}).status_code == 422
    assert admin.put(area_path, json={**area, "weekly_staffing": [{"weekday": 0, "start": "22:00", "end": "22:00"}]}).status_code == 422
    saved = admin.put(area_path, json=area)
    assert saved.status_code == 200, saved.text
    assert saved.json()["weekly_staffing"] == area["weekly_staffing"]
    approve_pilot(admin, area_path)
    coverage = "/api/v1/public/coverage?latitude=13.63&longitude=79.41&category=medical"
    assert client.get(coverage).json()["covered"] is False

    incident_id, _ = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident_id)
    path = f"/api/v1/incidents/{incident_id}/dispatch"
    assignment = {"ambulance_id": staff["ambulance"], "responder_id": staff["responder"]}
    assert operator.post(path, json=assignment).status_code == 409

    current = datetime(2026, 12, 21, 16, 30, tzinfo=timezone.utc)
    assert operator.post("/api/v1/operations/desk-duty", json={"action": "start"}).status_code == 200
    assert client.get(coverage).json()["covered"] is True
    current = datetime(2026, 12, 22, 0, 29, tzinfo=timezone.utc)
    assert operator.post("/api/v1/operations/desk-duty", json={"action": "start"}).status_code == 200
    assert client.get(coverage).json()["covered"] is True
    current = datetime(2026, 12, 22, 0, 30, tzinfo=timezone.utc)
    assert client.get(coverage).json()["covered"] is False
    assert operator.post(path, json=assignment).status_code == 409
    current = datetime(2026, 12, 21, 16, 30, tzinfo=timezone.utc)
    assert operator.post(path, json=assignment).status_code == 201


def test_live_desk_presence_expires_and_ends_on_logout(client, staff, authenticated, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings(), "pilot_dispatch_enforced", True)
    current = datetime.now(timezone.utc)
    monkeypatch.setattr("app.workflow.now", lambda: current)
    admin = authenticated("admin")
    operator = authenticated("operator")
    outsider = authenticated("outsider")
    duty = "/api/v1/operations/desk-duty"
    area = {
        "latitude": 13.63, "longitude": 79.41, "radius_km": 10, "active": True,
        "staffed_from": (current - timedelta(hours=1)).isoformat(),
        "staffed_until": (current + timedelta(hours=1)).isoformat(),
        "approval_reference": "Synthetic desk check-in pilot", "supported_categories": ["medical"],
    }
    area_path = f"/api/v1/organizations/{staff['organization']}/pilot-area"
    assert admin.put(area_path, json=area).status_code == 200
    approve_pilot(admin, area_path)
    coverage = "/api/v1/public/coverage?latitude=13.63&longitude=79.41&category=medical"
    assert admin.post(duty, json={"action": "start"}).status_code == 403
    assert outsider.post(duty, json={"action": "start"}).status_code == 200
    assert client.get(coverage).json()["covered"] is False
    incident_id, _ = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident_id)
    assignment = {"ambulance_id": staff["ambulance"], "responder_id": staff["responder"]}
    dispatch_path = f"/api/v1/incidents/{incident_id}/dispatch"
    unavailable = operator.post(dispatch_path, json=assignment)
    assert unavailable.status_code == 409 and "checked-in dispatch operator" in unavailable.text
    assert operator.post(duty, json={"action": "heartbeat"}).status_code == 409
    assert operator.post(duty, json={"action": "start"}).json()["active"] is True
    assert client.get(coverage).json()["covered"] is True
    current += timedelta(seconds=60)
    assert operator.post(duty, json={"action": "heartbeat"}).json()["active"] is True
    current += timedelta(seconds=31)
    assert client.get(coverage).json()["covered"] is True
    current += timedelta(seconds=60)
    assert operator.get(duty).json()["active"] is False
    assert client.get(coverage).json()["covered"] is False
    assert operator.post(duty, json={"action": "start"}).json()["active"] is True
    assert operator.post(duty, json={"action": "stop"}).json()["active"] is False
    assert client.get(coverage).json()["covered"] is False
    assert operator.post(duty, json={"action": "start"}).json()["active"] is True
    assert operator.post("/api/v1/auth/logout").status_code == 200
    assert client.get(coverage).json()["covered"] is False


def test_pilot_approval_is_independent_and_bound_to_reviewed_configuration(client, staff, authenticated):
    admin, operator = authenticated("admin"), authenticated("operator")
    current = datetime.now(timezone.utc)
    area_path = f"/api/v1/organizations/{staff['organization']}/pilot-area"
    approval_path = area_path.replace("/pilot-area", "/pilot-approval")
    area = {
        "latitude": 13.63, "longitude": 79.41, "radius_km": 10, "active": False,
        "staffed_from": (current - timedelta(hours=1)).isoformat(),
        "staffed_until": (current + timedelta(hours=1)).isoformat(),
        "approval_reference": "Synthetic scope reference", "supported_categories": ["medical"],
    }
    url = "/api/v1/public/coverage?latitude=13.63&longitude=79.41&category=medical"
    assert admin.put(area_path, json=area).status_code == 200
    assert operator.get(approval_path).status_code == 403
    approved = approve_pilot(admin, area_path)
    assert approved["status"] == "approved"
    assert client.get(url).json()["covered"] is False

    assert admin.put(area_path, json={**area, "active": True}).status_code == 200
    assert client.get(url).json()["covered"] is True
    changed = {**area, "active": True, "radius_km": 15}
    assert admin.put(area_path, json=changed).status_code == 200
    assert admin.get(approval_path).json()["status"] == "needs_review"
    assert client.get(url).json()["covered"] is False
    outdated = {key: approved[key] for key in ("policy_reference", "readiness_note", "fallback_procedure", "escalation_contact")}
    outdated["approval_revision"] = approved["approved_revision"]
    assert admin.put(approval_path, json=outdated).status_code == 409

    approve_pilot(admin, area_path)
    assert client.get(url).json()["covered"] is True
    assert admin.post(approval_path + "/suspend", json={"reason": "Synthetic operational pause"}).status_code == 200
    assert admin.get(approval_path).json()["status"] == "suspended"
    assert admin.get(area_path).json()["active"] is True
    assert client.get(url).json()["covered"] is False


def test_pilot_referrals_only_offer_and_use_approved_partner_hospitals(client, staff, authenticated, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings(), "pilot_dispatch_enforced", True)
    operator, admin = authenticated("operator"), authenticated("admin")
    current = datetime.now(timezone.utc)
    base = f"/api/v1/organizations/{staff['organization']}"
    area = {
        "latitude": 13.63, "longitude": 79.41, "radius_km": 10, "active": True,
        "staffed_from": (current - timedelta(hours=1)).isoformat(),
        "staffed_until": (current + timedelta(hours=1)).isoformat(),
        "approval_reference": "Synthetic pilot area", "supported_categories": ["medical"],
    }
    assert admin.put(base + "/pilot-area", json=area).status_code == 200
    approve_pilot(admin, base + "/pilot-area")
    incident_id, _ = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident_id)
    case = f"/api/v1/incidents/{incident_id}"
    assert operator.get(case + "/hospital-recommendations").json() == []
    assert operator.post(case + "/referrals", json={"capacity_id": staff["capacity"]}).status_code == 409
    partner_path = base + "/pilot-hospitals"
    assert operator.get(partner_path).status_code == 403
    current_selection = admin.get(partner_path).json()
    rejected = admin.put(partner_path, json={**current_selection, "hospital_ids": ["not-a-hospital"]})
    assert rejected.status_code == 422

    approved_selection = admin.put(partner_path, json={**current_selection, "hospital_ids": [staff["hospital_id"]]})
    assert approved_selection.status_code == 200, approved_selection.text
    assert admin.get(base + "/pilot-approval").json()["status"] == "needs_review"
    assert operator.post(case + "/referrals", json={"capacity_id": staff["capacity"]}).status_code == 409
    approve_pilot(admin, base + "/pilot-area")
    recommendations = operator.get(case + "/hospital-recommendations").json()
    assert len(recommendations) == 1
    assert recommendations[0]["name"] == "Fixture hospital"
    accepted = operator.post(case + "/referrals", json={"capacity_id": staff["capacity"]})
    assert accepted.status_code == 201, accepted.text
