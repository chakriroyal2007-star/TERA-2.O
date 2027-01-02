from datetime import timedelta
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Incident, User, now
from app.security import passwords
from conftest import dispatch, report, verify


def test_case_ownership_and_handoff_remain_within_dispatch(client, staff, authenticated):
    with SessionLocal() as db:
        next_operator = User(
            name="Relief operator", email="relief@example.com", role="operator", verified=True,
            organization_id=staff["organization"], password_hash=passwords.hash("test-passphrase-123"),
        )
        db.add(next_operator)
        db.commit()
        recipient_id = next_operator.id
        outsider_id = db.scalar(select(User.id).where(User.email == "outsider@example.com"))

    operator, relief, outsider, analyst = (authenticated(role) for role in ("operator", "relief", "outsider", "analyst"))
    incident_id, tracking_code = report(client)
    detail = f"/api/v1/incidents/{incident_id}"
    ownership = detail + "/dispatch-ownership"
    alerts = "/api/v1/operations/acknowledgements"
    with SessionLocal() as db:
        db.get(Incident, incident_id).created_at = now() - timedelta(hours=2)
        db.commit()

    assert operator.get(alerts).json()[0]["kind"] == "owner"
    assert operator.post(detail + "/acknowledge").status_code == 200
    assert operator.post(detail + "/acknowledge").status_code == 200
    assert operator.get(alerts).json() == []
    assert relief.post(detail + "/acknowledge").status_code == 409
    assert outsider.post(detail + "/acknowledge").status_code == 404
    assert operator.post(ownership, json={"action": "request_handoff", "recipient_id": outsider_id}).status_code == 404

    request = {"action": "request_handoff", "recipient_id": recipient_id}
    pending = operator.post(ownership, json=request)
    assert pending.status_code == 200, pending.text
    assert pending.json()["owner"]["id"] == staff["operator"]
    assert pending.json()["handoff_recipient"]["id"] == recipient_id
    assert operator.post(ownership, json=request).json() == pending.json()
    assert relief.get(alerts).json()[0]["kind"] == "incoming_handoff"
    with SessionLocal() as db:
        db.get(Incident, incident_id).dispatch_transfer_since = now() - timedelta(hours=2)
        db.commit()
    assert operator.get(alerts).json()[0]["kind"] == "handoff"
    assert outsider.get(alerts).json() == []

    assert relief.post(ownership, json={"action": "accept_handoff"}).json()["owner"]["id"] == recipient_id
    assert relief.post(ownership, json={"action": "accept_handoff"}).status_code == 200
    assert operator.get(alerts).json() == []
    fallback = {"action": "log_fallback", "channel": "supervisor", "reason": "Synthetic contact outcome"}
    assert operator.post(ownership, json=fallback).status_code == 403
    assert relief.post(ownership, json=fallback).status_code == 200
    events = operator.get(detail).json()["events"]
    assert sum(event["kind"] == "incident.acknowledged" for event in events) == 1
    assert sum(event["kind"] == "dispatch.ownership_accepted" for event in events) == 2
    assert fallback["reason"] in operator.get(detail).text
    assert fallback["reason"] not in analyst.get(detail).text
    tracking = client.get(f"/api/v1/public/track/{tracking_code}")
    assert "incident.acknowledged" in tracking.text
    assert fallback["reason"] not in tracking.text
    assert "Relief operator" not in tracking.text


def test_supervisor_takes_over_an_unavailable_owner_and_terminal_case_rejects_changes(client, staff, authenticated):
    admin, operator = authenticated("admin"), authenticated("operator")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    detail = f"/api/v1/incidents/{incident_id}"
    ownership = detail + "/dispatch-ownership"
    assert operator.get(detail).json()["dispatch_ownership"]["owner"]["id"] == staff["operator"]
    data = {"action": "supervisor_takeover", "reason": "Operator unavailable"}
    assert operator.post(ownership, json=data).status_code == 403
    assert admin.post(ownership, json={"action": "supervisor_takeover"}).status_code == 422
    with SessionLocal() as db:
        db.get(User, staff["operator"]).suspended = True
        db.commit()
    assert admin.get("/api/v1/operations/acknowledgements").json()[0]["kind"] == "owner_unavailable"
    taken = admin.post(ownership, json=data)
    assert taken.status_code == 200, taken.text
    assert taken.json()["owner"]["id"] == staff["admin"]
    with SessionLocal() as db:
        db.get(Incident, incident_id).status = "closed"
        db.commit()
    assert admin.post(ownership, json=data).status_code == 409


def test_reporter_can_distinguish_a_saved_report_assignment_and_crew_acceptance(client, staff, authenticated):
    operator, responder = authenticated("operator"), authenticated("responder")
    incident_id, code = report(client)
    tracking = f"/api/v1/public/track/{code}"
    assert client.get(tracking).json()["response_stage"] == "received"
    verify(operator, incident_id)
    assert client.get(tracking).json()["response_stage"] == "dispatch_review"
    mission = dispatch(operator, incident_id, staff)
    assert client.get(tracking).json()["response_stage"] == "assigned"
    response = responder.post(f"/api/v1/missions/{mission}/progress", json={"status": "acknowledged", "expected_status": "assigned"})
    assert response.status_code == 200, response.text
    assert client.get(tracking).json()["response_stage"] == "acknowledged"


def test_verified_medical_case_without_an_active_crew_stays_in_dispatch_follow_up(client, staff, authenticated):
    from app.models import IncidentStatusHistory

    operator = authenticated("operator")
    outsider = authenticated("outsider")
    incident_id, _ = report(client, category="medical")
    verify(operator, incident_id)
    with SessionLocal.begin() as db:
        verified = db.scalar(select(IncidentStatusHistory).where(
            IncidentStatusHistory.incident_id == incident_id, IncidentStatusHistory.new_status == "verified",
        ))
        verified.created_at = now() - timedelta(minutes=15)
        db.get(Incident, incident_id).intake_coverage = "covered"

    alerts = "/api/v1/operations/acknowledgements"
    assert any(row["kind"] == "awaiting_crew" and row["incident_id"] == incident_id for row in operator.get(alerts).json())
    assert outsider.get(alerts).json() == []
    dispatch(operator, incident_id, staff)
    assert not any(row["kind"] == "awaiting_crew" for row in operator.get(alerts).json())


def test_external_response_requires_confirmed_partner_and_preserves_case_ownership(client, staff, authenticated, monkeypatch):
    from uuid import uuid4

    from app.models import Event, Patient
    from app.workflow import EXTERNAL_HANDOFF_EVENT

    operator = authenticated("operator")
    outsider = authenticated("outsider")
    incident_id, tracking_code = report(client)
    verify(operator, incident_id)
    case_path = f"/api/v1/incidents/{incident_id}"
    path = case_path + "/dispatch-ownership"
    tracker = f"/api/v1/public/track/{tracking_code}"

    def update(payload, actor=operator):
        return actor.post(path, json={"action": "external_response", "external_response": payload})

    request = {
        "request_id": str(uuid4()), "state": "requested", "provider": "Synthetic mutual aid desk",
        "channel": "radio", "note": "Synthetic request for backup ambulance",
    }
    assert update(request, outsider).status_code == 404
    requested = update(request)
    assert requested.status_code == 200, requested.text
    snapshot = requested.json()["external_response"]
    assert update(request).json()["external_response"] == snapshot
    assert update({**request, "request_id": str(uuid4())}).status_code == 409
    assert update({**request, "note": "Different request"}).status_code == 409
    assert client.get(tracker).json()["response_stage"] == "dispatch_review"

    alerts = "/api/v1/operations/acknowledgements"
    with monkeypatch.context() as clock:
        clock.setattr("app.workflow.now", lambda: now() + timedelta(minutes=15))
        assert any(a["kind"] == "external_response" for a in operator.get(alerts).json())
        assert outsider.get(alerts).json() == []
    assert operator.post(case_path + "/close", json={"text": "Premature closure"}).status_code == 409
    assert operator.post(case_path + "/status", json={"status": "resolved"}).status_code == 409

    acceptance = {
        "request_id": request["request_id"], "state": "accepted", "version": snapshot["version"],
        "note": "Partner confirmed the request",
    }
    assert update(acceptance).status_code == 422
    acceptance["confirmation"] = "Synthetic duty officer"
    accepted = update(acceptance).json()
    assert accepted["owner"]["id"] == staff["operator"]
    assert accepted["external_response"]["state"] == "accepted"
    assert update(acceptance).json()["external_response"] == accepted["external_response"]
    assert update({**acceptance, "state": "declined"}).status_code == 409
    tracking = client.get(tracker)
    assert tracking.json()["response_stage"] == "external_response_accepted"
    assert request["provider"] not in tracking.text
    assert acceptance["confirmation"] not in tracking.text
    assert request["provider"] not in authenticated("analyst").get(case_path).text

    completion = {
        "request_id": request["request_id"], "state": "completed", "version": accepted["external_response"]["version"],
        "confirmation": "Synthetic outcome reference", "note": "Partner verbally confirmed their response outcome",
    }
    with SessionLocal.begin() as db:
        patient = Patient(incident_id=incident_id)
        db.add(patient)
        db.flush()
        patient_id = patient.id
    assert update(completion).json()["can_close_external_only"] is False
    assert operator.post(case_path + "/status", json={"status": "resolved"}).status_code == 409
    assert operator.post(case_path + "/close", json={"text": "Synthetic conclusion"}).status_code == 409
    assert client.get(tracker).json()["response_stage"] == "external_response_completed"
    assert not any(a["kind"] == "external_response" for a in operator.get(alerts).json())
    with SessionLocal.begin() as db:
        assert len(db.scalars(select(Event).where(Event.incident_id == incident_id, Event.kind == EXTERNAL_HANDOFF_EVENT)).all()) == 3
        db.delete(db.get(Patient, patient_id))

    assert operator.post(case_path + "/close", json={"text": "Synthetic conclusion"}).json()["status"] == "closed"
    assert client.get(tracker).json()["response_stage"] == "closed"
