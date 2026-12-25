from app.db import SessionLocal
from app.models import Ambulance, User
from app.security import passwords
from conftest import dispatch, report, verify


def test_assignment_inbox_preserves_recipient_and_read_state(client, staff, authenticated):
    operator, responder = authenticated("operator"), authenticated("responder")
    with SessionLocal() as db:
        replacement = User(
            email="replacement@example.com", name="Replacement responder", role="responder",
            organization_id=staff["organization"], verified=True,
            password_hash=passwords.hash("test-passphrase-123"),
        )
        vehicle = Ambulance(organization_id=staff["organization"], registration="FIXTURE-REPLACEMENT")
        db.add_all([replacement, vehicle])
        db.commit()
        alternate = {"new_responder_id": replacement.id, "new_ambulance_id": vehicle.id}
    other = authenticated("replacement")

    inbox = "/api/v1/responder/notifications"
    incident_id, _ = report(client, description="Private synthetic incident description")
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    assert operator.get(inbox).status_code == 403
    received = responder.get(inbox).json()
    assert received["unread_count"] == 1
    notification = received["items"][0]
    assert notification["kind"] == "assignment"
    assert notification["mission_id"] == mission_id
    assert notification["case_id"]
    assert "description" not in notification
    assert other.get(inbox).json() == {"unread_count": 0, "items": []}
    read = f"{inbox}/{notification['id']}/read"
    assert other.post(read).status_code == 404
    first = responder.post(read).json()
    assert first["read_at"]
    assert responder.post(read).json() == first
    assert responder.get(inbox).json()["unread_count"] == 0
    assert responder.get("/api/v1/missions").json()[0]["status"] == "assigned"

    reassign = operator.post(f"/api/v1/missions/{mission_id}/reassign", json={**alternate, "reason": "Fixture replacement"})
    assert reassign.status_code == 200, reassign.text
    replacement_id = reassign.json()["new_mission"]["id"]
    previous = responder.get(inbox).json()
    assert [item["kind"] for item in previous["items"]] == ["reassigned", "assignment"]
    assert all(item["mission_id"] == mission_id for item in previous["items"])
    new = other.get(inbox).json()
    assert new["unread_count"] == 1
    assert [item["kind"] for item in new["items"]] == ["replacement_assignment"]
    assert new["items"][0]["mission_id"] == replacement_id
    assert operator.post(f"/api/v1/missions/{replacement_id}/cancel", json={"reason": "Fixture cancellation"}).status_code == 200
    cancelled = other.get(inbox, params={"limit": 1}).json()
    assert cancelled["unread_count"] == 2
    assert [item["kind"] for item in cancelled["items"]] == ["cancelled"]
    assert cancelled["items"][0]["mission_status"] == "cancelled"
