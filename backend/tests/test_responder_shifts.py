from app.db import SessionLocal
from app.models import Ambulance, User
from app.security import passwords
from conftest import report, verify


def test_shift_readiness_controls_dispatch_and_vehicle_reservation(client, staff, authenticated):
    with SessionLocal() as db:
        second = User(
            name="Second fixture responder", email="second@example.com", role="responder",
            organization_id=staff["organization"], verified=True,
            password_hash=passwords.hash("test-passphrase-123"),
        )
        outsider_vehicle = Ambulance(organization_id=staff["hospital_org"], registration="OTHER-SHIFT")
        db.add_all([second, outsider_vehicle])
        db.commit()
        second_id, outsider_id = second.id, outsider_vehicle.id

    responder = authenticated("responder")
    other = authenticated("second")
    operator = authenticated("operator")
    shift = "/api/v1/responder/shift"
    ambulance = {"ambulance_id": staff["ambulance"]}
    assert operator.get(shift).status_code == 403
    assert responder.post(shift + "/start", json={"ambulance_id": outsider_id}).status_code == 404
    assert responder.get(shift).json()["vehicles"] == [{"id": staff["ambulance"], "registration": "FIXTURE-001"}]
    started = responder.post(shift + "/start", json=ambulance)
    assert started.status_code == 200, started.text
    assert started.json()["available"] is False
    assert responder.post(shift + "/start", json=ambulance).json()["id"] == started.json()["id"]
    assert other.post(shift + "/start", json=ambulance).status_code == 409
    assert other.get(shift).json()["vehicles"] == []

    incident_id, _ = report(client)
    verify(operator, incident_id)
    dispatch = f"/api/v1/incidents/{incident_id}/dispatch"
    assert operator.post(dispatch, json={**ambulance, "responder_id": second_id}).status_code == 409
    assert operator.post(dispatch, json={**ambulance, "responder_id": staff["responder"]}).status_code == 409
    assert responder.post(shift + "/readiness", json={"vehicle_ready": False, "available": True}).status_code == 409
    ready = responder.post(shift + "/readiness", json={"vehicle_ready": True, "available": True})
    assert ready.status_code == 200
    assert ready.json()["ready_at"] and ready.json()["available"]
    listed = operator.get("/api/v1/responders").json()
    assert any(user["id"] == staff["responder"] and user["available"]
               and user["shift_vehicle_id"] == staff["ambulance"] for user in listed)
    assigned = operator.post(dispatch, json={**ambulance, "responder_id": staff["responder"]})
    assert assigned.status_code == 201, assigned.text
    assert responder.post(shift + "/end").status_code == 409

    cancelled = responder.post(f"/api/v1/missions/{assigned.json()['id']}/cancel", json={"reason": "Fixture decline"})
    assert cancelled.status_code == 200, cancelled.text
    ended = responder.post(shift + "/end")
    assert ended.status_code == 200 and ended.json()["ended_at"]
    assert responder.get(shift).json()["shift"] is None
    assert other.post(shift + "/start", json=ambulance).status_code == 200


def test_dispatch_recommendations_use_shift_eligibility_and_incident_organization(client, staff, authenticated):
    with SessionLocal() as db:
        db.add_all([
            Ambulance(organization_id=staff["organization"], registration="UNRESERVED-FIXTURE"),
            Ambulance(organization_id=staff["hospital_org"], registration="OUTSIDE-FIXTURE"),
        ])
        db.commit()

    operator = authenticated("operator")
    admin = authenticated("admin")
    responder = authenticated("responder")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    path = f"/api/v1/dispatch/recommendations/{incident_id}"
    shift = "/api/v1/responder/shift"

    def ranked(actor):
        response = actor.get(path)
        assert response.status_code == 200, response.text
        return response.json()["all_ranked_ambulances"]

    assert {entry["registration"] for entry in ranked(admin)} == {"FIXTURE-001", "UNRESERVED-FIXTURE"}
    assert all(entry["breakdown"]["readiness_score"] == 0 for entry in ranked(operator))
    assert responder.post(shift + "/start", json={"ambulance_id": staff["ambulance"]}).status_code == 200
    assert ranked(operator) == []
    assert responder.post(shift + "/readiness", json={"vehicle_ready": True, "available": True}).status_code == 200

    candidates = ranked(operator)
    assert len(candidates) == 1
    assert candidates[0]["ambulance_id"] == staff["ambulance"]
    assert candidates[0]["shift_responder_id"] == staff["responder"]
    assert candidates[0]["breakdown"]["readiness_score"] == 100
    assert candidates[0]["eta_minutes"] is None

    assert responder.post(shift + "/readiness", json={"vehicle_ready": True, "available": False}).status_code == 200
    assert ranked(operator) == []


def test_fleet_service_change_clears_readiness_and_blocks_live_mission(client, staff, authenticated):
    from sqlalchemy import select
    from app.models import Audit

    with SessionLocal.begin() as db:
        foreign = Ambulance(organization_id=staff["hospital_org"], registration="FOREIGN-PRIVATE")
        db.add(foreign)
    admin, operator, analyst, responder = map(authenticated, ("admin", "operator", "analyst", "responder"))
    fleet = "/api/v1/ambulances"
    path = fleet + "/" + staff["ambulance"]
    for actor in (operator, analyst):
        assert {item["registration"] for item in actor.get(fleet).json()} == {"FIXTURE-001"}
    assert "FOREIGN-PRIVATE" in {item["registration"] for item in admin.get(fleet).json()}
    assert operator.patch(path, json={"active": False}).status_code == 403
    shift = "/api/v1/responder/shift"
    readiness = {"vehicle_ready": True, "available": True}
    assert responder.post(shift + "/start", json={"ambulance_id": staff["ambulance"]}).status_code == 200
    assert responder.post(shift + "/readiness", json=readiness).status_code == 200
    incident, _ = report(client)
    verify(operator, incident)
    dispatch = f"/api/v1/incidents/{incident}/dispatch"
    resource = {"ambulance_id": staff["ambulance"], "responder_id": staff["responder"]}
    assignment = operator.post(dispatch, json=resource)
    assert assignment.status_code == 201, assignment.text
    reason = "Scheduled fixture inspection"
    assert admin.patch(path, json={"active": False, "service_reason": reason}).status_code == 409
    assert responder.post(f"/api/v1/missions/{assignment.json()['id']}/cancel", json={"reason": "Fixture decline"}).status_code == 200
    assert admin.patch(path, json={"active": False, "service_reason": reason}).status_code == 200
    unavailable = responder.get(shift).json()["shift"]
    assert unavailable["ready_at"] is None and unavailable["available"] is False
    assert responder.post(shift + "/readiness", json=readiness).status_code == 409
    assert admin.patch(path, json={"active": True, "service_reason": "Fixture inspection completed"}).status_code == 200
    assert operator.post(dispatch, json=resource).status_code == 409
    assert responder.post(shift + "/readiness", json=readiness).status_code == 200
    assert operator.post(dispatch, json=resource).status_code == 201
    with SessionLocal() as db:
        entries = db.scalars(select(Audit).where(Audit.action == "ambulance.updated", Audit.target == staff["ambulance"])).all()
        assert reason in {row.details["service_reason"] for row in entries}
