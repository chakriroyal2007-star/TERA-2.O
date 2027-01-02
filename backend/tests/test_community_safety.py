from datetime import timedelta
from io import BytesIO
from uuid import uuid4

from PIL import Image

from app.config import CampusAccessPoint, settings
from app.db import SessionLocal
from app.models import Incident, SafetyCheckIn, now
from app.safety_checkin_worker import process_safety_check_in, process_safety_reminder
from app.safety_checkins import contact_token
from conftest import dispatch, report, verify


def test_confirmed_response_keeps_incident_reporter_and_entrance_separate(client, staff, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "campus_access_points", [
        CampusAccessPoint(name="Campus", ambulance_entrance="North gate", latitude=17.42, longitude=78.47),
    ])
    operator, responder = authenticated("operator"), authenticated("responder")
    incident_id, code = report(client)
    tracking = f"/api/v1/public/track/{code}"
    before = client.get(tracking).json()
    with SessionLocal.begin() as db:
        incident = db.get(Incident, incident_id)
        incident.intake_coverage = "covered"
        incident.created_at = now() - timedelta(hours=1)
    assert client.get(tracking).json()["response_attention"] == "acknowledgement_overdue"
    assert any(alert["kind"] == "owner" for alert in operator.get("/api/v1/operations/acknowledgements").json())
    body = {"request_key": str(uuid4()), "entrance": "Campus · North gate", "latitude": 17.41, "longitude": 78.46}
    update = client.post(tracking + "/meeting-location", json=body)
    assert update.status_code == 200, update.text
    assert client.post(tracking + "/meeting-location", json=body).status_code == 200
    after = client.get(tracking).json()
    assert after["incident_location"] == before["incident_location"]
    assert after["response_locations"] == {
        "caller_gps_received": True, "landmark_received": False, "crew_entrance": "Campus · North gate",
    }
    reporter = operator.get(f"/api/v1/incidents/{incident_id}").json()["reporter_meeting_location"]
    assert (reporter["latitude"], reporter["entrance_latitude"]) == (17.41, 17.42)
    verify(operator, incident_id)
    assert client.get(tracking).json()["response_attention"] is None
    mission = dispatch(operator, incident_id, staff)
    mission_view = next(row for row in responder.get("/api/v1/missions").json() if row["id"] == mission)
    assert mission_view["crew_entrance"] == "Campus · North gate"
    assert "17.42,78.47" in mission_view["crew_entrance_nav_url"]


def test_check_in_delivery_is_scheduled_private_and_revocable(client, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "safety_check_in_enabled", True)
    citizen, other = authenticated("citizen"), authenticated("outsider")
    path = "/api/v1/account/safety-check-ins"
    data = {"request_key": str(uuid4()), "recipient": "friend@example.com", "minutes": 5,
            "latitude": 17.41, "longitude": 78.46}
    created = citizen.post(path, json=data)
    assert created.status_code == 201, created.text
    id = created.json()["id"]
    assert citizen.post(path, json=data).json()["id"] == id
    assert other.post(f"{path}/{id}/safe").status_code == 404
    link = {"id": id, "token": contact_token(id)}
    lookup = "/api/v1/public/safety-contact"
    assert client.post(lookup, json=link).status_code == 404
    delivered = []

    def smtp(recipient, subject, body, **kwargs):
        delivered.append((recipient, subject, body))

    assert not process_safety_check_in(smtp)
    assert not process_safety_reminder(smtp)
    with SessionLocal.begin() as db:
        db.get(SafetyCheckIn, id).reminder_at = now() - timedelta(seconds=1)
    assert process_safety_reminder(smtp)
    assert delivered[0][0] == "citizen@example.com"

    with SessionLocal.begin() as db:
        row = db.get(SafetyCheckIn, id)
        row.deadline = row.next_attempt = now() - timedelta(seconds=1)

    def unavailable(*args, **kwargs):
        raise OSError("synthetic SMTP outage")

    assert process_safety_check_in(unavailable)
    assert citizen.get(path).json()["check_ins"][0]["status"] == "retrying"
    with SessionLocal.begin() as db:
        db.get(SafetyCheckIn, id).next_attempt = now() - timedelta(seconds=1)
    assert process_safety_check_in(smtp)
    assert delivered[1][0] == "friend@example.com"
    assert "17.41" not in delivered[1][2]
    assert client.post(lookup, json=link).json()["latitude"] == 17.41
    assert citizen.post(f"{path}/{id}/safe").json()["status"] == "safe"
    assert client.post(lookup, json=link).status_code == 404
    assert not process_safety_check_in(smtp)


def test_hazard_triage_groups_reports_keeps_photos_private_and_confirms_repairs(client, staff, authenticated):
    admin, operator, outsider = (authenticated(role) for role in ("admin", "operator", "outsider"))
    intake = "/api/v1/public/hazards"
    desk = "/api/v1/operations/hazards"
    photo = BytesIO()
    Image.new("RGB", (10, 10)).save(photo, format="PNG")
    first, second = str(uuid4()), str(uuid4())
    data = {"request_key": first, "category": "flooding", "description": "Water across the campus entrance",
            "latitude": "17.41", "longitude": "78.46"}
    saved = client.post(intake, data=data, files={"photo": ("hazard.png", photo.getvalue(), "image/png")})
    assert saved.status_code == 201, saved.text
    assert client.post(intake, data=data).status_code == 201
    assert client.post(intake, data={**data, "request_key": second, "latitude": "17.4101"}).status_code == 201
    listing = admin.get(desk)
    assert listing.status_code == 200, listing.text
    duplicate, primary = listing.json()["items"]
    assert primary["has_photo"]
    path = f"{desk}/{primary['id']}"
    assert operator.get(path + "/photo").status_code == 404
    assert admin.get(path + "/photo").headers["content-type"] == "image/jpeg"
    assert admin.post(path, json={"action": "fixed"}).status_code == 409
    assert admin.post(path, json={"action": "verified"}).status_code == 200
    assert admin.post(f"{desk}/{duplicate['id']}", json={"action": "duplicate", "duplicate_of": primary["id"]}).status_code == 200
    assert admin.post(path, json={"action": "assigned", "organization_id": staff["organization"]}).status_code == 200
    assert outsider.get(desk).json()["items"] == []
    assert operator.post(path, json={"action": "fixed"}).status_code == 200
    status = client.post(intake + "/status", json={"request_key": second}).json()
    assert status["grouped"]
    assert [row["status"] for row in status["history"]] == ["reported", "verified", "assigned", "fixed"]


def test_staffed_overdue_case_notifies_configured_backup_once(client, monkeypatch):
    from app import dispatch_backup

    monkeypatch.setattr(settings(), "dispatch_backup_desks", {"Campus partner": "backup@example.com"})
    monkeypatch.setattr(dispatch_backup, "staffed_coverage_organizations", lambda *_: ["Campus partner"])
    id, _ = report(client)
    with SessionLocal.begin() as db:
        incident = db.get(Incident, id)
        incident.latitude = 17.41
        incident.longitude = 78.46
        incident.created_at = now() - timedelta(minutes=15)
        incident.intake_coverage = "covered"
    delivered = []
    dispatch_backup.queue_backup_alerts()
    dispatch_backup.queue_backup_alerts()
    assert dispatch_backup.process_backup_alert(lambda *args, **kwargs: delivered.append(args))
    assert delivered[0][0] == "backup@example.com"
    assert "17.41" not in delivered[0][2]
    assert not dispatch_backup.process_backup_alert(lambda *args, **kwargs: delivered.append(args))


def test_pilot_landmark_escalates_without_contacting_a_report_only_case(client, monkeypatch):
    from app import dispatch_backup

    landmark_id, _ = report(client)
    outside_id, _ = report(client)
    monkeypatch.setattr(settings(), "pilot_dispatch_enforced", True)
    monkeypatch.setattr(settings(), "dispatch_intake_backup_email", "triage@example.com")
    with SessionLocal.begin() as db:
        for incident_id, coverage in ((landmark_id, "location_unknown"), (outside_id, "outside")):
            incident = db.get(Incident, incident_id)
            incident.latitude = incident.longitude = None
            incident.created_at = now() - timedelta(minutes=15)
            incident.intake_coverage = coverage

    delivered = []
    dispatch_backup.queue_backup_alerts()
    assert dispatch_backup.process_backup_alert(lambda *args, **kwargs: delivered.append(args))
    assert delivered[0][0] == "triage@example.com"
    with SessionLocal() as db:
        assert db.get(Incident, landmark_id).case_id in delivered[0][2]
        assert db.get(Incident, outside_id).case_id not in delivered[0][2]
    assert not dispatch_backup.process_backup_alert(lambda *args, **kwargs: delivered.append(args))
