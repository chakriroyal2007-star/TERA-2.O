from datetime import timedelta
from uuid import uuid4

from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal
from app.models import (
    Incident,
    OperatorDeskDuty,
    PilotOperatingApproval,
    PilotServiceArea,
    Session,
    now,
)
from app.security import redis
from app.worker_status import WorkerHeartbeat

STATUS = "/api/v1/public/intake-status"
INTAKE = "/api/v1/public/incidents"
REPORT = {
    "category": "medical",
    "address": "Synthetic pilot entrance",
    "description": "Synthetic public intake availability test.",
    "latitude": 13.63,
    "longitude": 79.42,
    "idempotency_key": "public-intake-regression-fixture",
}


def make_production(monkeypatch):
    config = settings()
    monkeypatch.setattr(config, "environment", "production")
    monkeypatch.setattr(config, "testing", False)
    monkeypatch.setattr(config, "pilot_dispatch_enforced", True)
    return config


def test_preview_closes_new_reports_and_drafts_but_preserves_tracking(client, monkeypatch):
    saved = client.post(INTAKE, json=REPORT)
    assert saved.status_code == 201
    ticket = saved.json()
    make_production(monkeypatch)
    status = client.get(STATUS)
    assert status.json() == {"state": "preview"}
    assert status.headers["cache-control"] == "no-store"
    rejected = client.post(INTAKE, json={**REPORT, "idempotency_key": "new-report-when-preview"})
    assert rejected.status_code == 503
    assert "112" in rejected.json()["detail"]
    assert client.post("/api/v1/voice/extract", json={"transcript": REPORT["description"]}).status_code == 503
    assert client.post("/api/v1/voice/transcribe", files={"file": ("voice.wav", b"fixture", "audio/wav")}).status_code == 503
    assert client.post("/api/v1/public/evidence", files={"file": ("photo.jpg", b"fixture", "image/jpeg")}).status_code == 503
    retry = client.post(INTAKE, json=REPORT)
    assert retry.status_code == 201
    assert retry.json()["id"] == ticket["id"]
    assert client.get(f'/api/v1/public/track/{ticket["tracking_code"]}').status_code == 200
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Incident)) == 1


def test_receipt_recovery_is_read_only_and_available_with_intake_closed(client, monkeypatch):
    path = "/api/v1/public/incident-receipts"
    key = str(uuid4())
    payload = {"idempotency_key": key}
    assert client.post(path, json=payload).status_code == 404
    assert client.post(path, json={"idempotency_key": "short"}).status_code == 422
    saved = client.post(INTAKE, json={**REPORT, **payload})
    assert saved.status_code == 201

    make_production(monkeypatch)
    recovered = client.post(path, json=payload)
    assert recovered.status_code == 200
    assert recovered.headers["cache-control"] == "no-store"
    assert recovered.json()["case_id"] == saved.json()["case_id"]
    assert recovered.json()["tracking_code"] == saved.json()["tracking_code"]
    assert client.post(path, json={"idempotency_key": str(uuid4())}).status_code == 404
    code = saved.json()["tracking_code"]
    assert client.post(f"/api/v1/public/track/{code}/rotate", json={"request_key": str(uuid4())}).status_code == 200
    assert client.post(path, json=payload).status_code == 409
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Incident)) == 1


def test_hosted_preview_cannot_inherit_live_reporting_flags(client, monkeypatch):
    config = make_production(monkeypatch)
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "preview")
    monkeypatch.setattr(config, "public_emergency_intake_enabled", True)
    assert client.get(STATUS).json() == {"state": "preview"}


def test_report_only_saves_reports_without_dispatch(client, monkeypatch):
    config = make_production(monkeypatch)
    monkeypatch.setattr(config, "public_emergency_intake_enabled", True)
    monkeypatch.setattr(config, "pilot_dispatch_enforced", False)
    assert client.get(STATUS).json() == {"state": "report_only"}
    referral = client.post(INTAKE, json={**REPORT, "hospital_id": "direct-referral"})
    assert referral.status_code == 422
    assert referral.json()["detail"] == "Hospital referrals require dispatch coordination"
    saved = client.post(INTAKE, json=REPORT)
    assert saved.status_code == 201
    assert saved.json()["intake_coverage"] == "outside"
    tracking = client.get(f'/api/v1/public/track/{saved.json()["tracking_code"]}')
    assert tracking.status_code == 200
    assert tracking.json()["response_attention"] == "outside_coverage"

    monkeypatch.setattr(redis, "ping", lambda: False)
    assert client.get(STATUS).json() == {"state": "unavailable"}
    assert client.post(INTAKE, json={**REPORT, "idempotency_key": "dependency-down-fixture"}).status_code == 503
    assert client.post(INTAKE, json=REPORT).json()["id"] == saved.json()["id"]


def test_open_intake_requires_worker_current_approval_and_desk(client, staff, authenticated, monkeypatch):
    config = make_production(monkeypatch)
    monkeypatch.setattr(config, "public_emergency_intake_enabled", True)
    assert client.get(STATUS).json() == {"state": "unavailable"}
    WorkerHeartbeat("reservation").publish("running")
    assert client.get(STATUS).json() == {"state": "unstaffed"}
    start = now()
    operator = authenticated("operator")
    assert operator.post("/api/v1/operations/desk-duty", json={"action": "start"}).status_code == 200
    with SessionLocal() as db:
        area = PilotServiceArea(
            organization_id=staff["organization"], latitude=13.63, longitude=79.42, radius_km=5,
            staffed_from=start - timedelta(minutes=1), staffed_until=start + timedelta(minutes=10),
            active=True, approval_reference="synthetic-test", supported_categories=["medical"],
        )
        db.add(area)
        db.commit()
    assert client.get(STATUS).json() == {"state": "unstaffed"}
    with SessionLocal() as db:
        db.add(PilotOperatingApproval(
            organization_id=staff["organization"], approved_revision=1, active=True,
            policy_reference="synthetic-test", readiness_note="Synthetic drill",
            escalation_contact="Test desk", fallback_procedure="Synthetic phone drill", reviewed_at=start,
        ))
        db.commit()

    assert client.get(STATUS).json() == {"state": "open"}
    with monkeypatch.context() as outage:
        outage.setattr("app.main.readiness_status", lambda db: {"status": "degraded"})
        assert client.get(STATUS).json() == {"state": "unavailable"}
        assert client.post(INTAKE, json=REPORT).status_code == 503
    assert client.post(INTAKE, json={**REPORT, "latitude": 19.0}).status_code == 409
    assert client.post(INTAKE, json={**REPORT, "category": "fire"}).status_code == 409
    saved = client.post(INTAKE, json=REPORT)
    assert saved.status_code == 201
    assert saved.json()["intake_coverage"] == "covered"

    landmark_report = {**REPORT, "latitude": None, "longitude": None, "idempotency_key": "pilot-landmark-report"}
    assert client.post(INTAKE, json=landmark_report).status_code == 409
    monkeypatch.setattr(config, "dispatch_intake_backup_email", "triage@example.com")
    assert client.post(INTAKE, json={**landmark_report, "category": "fire"}).status_code == 409
    landmark = client.post(INTAKE, json=landmark_report)
    assert landmark.status_code == 201
    assert landmark.json()["intake_coverage"] == "location_unknown"
    case_path = f'/api/v1/incidents/{landmark.json()["id"]}'
    pin = {"latitude": 13.63, "longitude": 79.42, "source": "caller_confirmed"}
    ownership = case_path + "/dispatch-ownership"
    location_change = {"action": "confirm_location", "location": pin}
    assert operator.post(ownership, json=location_change).status_code == 403
    assert operator.post(case_path + "/acknowledge").status_code == 200
    assert operator.post(ownership, json={**location_change, "location": {**pin, "latitude": 19}}).status_code == 409
    assert operator.post(ownership, json=location_change).status_code == 200
    assert operator.post(ownership, json=location_change).status_code == 409
    detail = operator.get(case_path).json()
    assert detail["latitude"] == pin["latitude"]
    assert detail["intake_coverage"] == "covered"
    assert any(event["kind"] == "dispatch.location_confirmed" for event in detail["events"])

    with SessionLocal() as db:
        duty = db.scalar(select(OperatorDeskDuty).join(Session, Session.family_id == OperatorDeskDuty.session_family_id))
        duty.expires_at = start - timedelta(seconds=1)
        db.commit()
    assert client.get(STATUS).json() == {"state": "unstaffed"}
    assert client.post(INTAKE, json={**REPORT, "idempotency_key": "report-after-duty-expired"}).status_code == 503
    redis.delete("tera:worker:reservation")
    assert client.get(STATUS).json() == {"state": "unavailable"}
