from app.db import SessionLocal
from app.models import Capacity, Department, Hospital, Patient
from conftest import dispatch, report, verify


def test_confirmed_entrance_is_private_to_hospital_and_scoped_to_mission_patients(client, staff, authenticated):
    coordinator = authenticated("hospital")
    operator = authenticated("operator")
    responder = authenticated("responder")
    hospital_id = staff["hospital_id"]
    path = f"/api/v1/hospitals/{hospital_id}/emergency-access"
    access = {
        "entrance_latitude": 13.630123, "entrance_longitude": 79.421234,
        "ambulance_access_instructions": "Synthetic ambulance gate",
    }
    assert operator.put(path, json=access).status_code == 403
    assert coordinator.put(path, json={**access, "entrance_longitude": None}).status_code == 422
    saved = coordinator.put(path, json=access)
    assert saved.status_code == 200, saved.text
    assert saved.json()["emergency_access_verified_at"]

    incident_id, _ = report(client)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)

    with SessionLocal.begin() as db:
        other_hospital = Hospital(
            organization_id=staff["organization"], name="Other fixture hospital", latitude=12.0, longitude=78.0,
        )
        db.add(other_hospital)
        db.flush()
        department = Department(hospital_id=other_hospital.id, name="Emergency")
        db.add(department)
        db.flush()
        capacity = Capacity(department_id=department.id, kind="emergency", total=3)
        assigned = Patient(incident_id=incident_id, mission_id=mission_id)
        other = Patient(incident_id=incident_id)
        db.add_all([capacity, assigned, other])
        db.flush()
        assigned_id, other_id, other_capacity_id = assigned.id, other.id, capacity.id

    refer = f"/api/v1/incidents/{incident_id}/referrals"
    request = {"patient_id": assigned_id, "capacity_id": staff["capacity"]}
    first = operator.post(refer, json=request)
    assert first.status_code == 201, first.text
    own_referral_id = first.json()["id"]
    assert operator.post(refer, json=request).status_code == 409
    second = operator.post(refer, json={"patient_id": other_id, "capacity_id": other_capacity_id})
    assert second.status_code == 201, second.text

    def mission():
        return next(item for item in responder.get("/api/v1/missions").json() if item["id"] == mission_id)

    assert mission()["referral_id"] == own_referral_id
    assert mission()["hospital_nav_url"] is None
    confirmed = coordinator.post(f"/api/v1/referrals/{own_referral_id}/decision", json={"accept": True, "reason": "Fixture capacity confirmed"})
    assert confirmed.status_code == 200, confirmed.text
    destination = mission()
    assert destination["hospital_nav_url"].endswith("13.630123,79.421234")
    assert destination["hospital"]["ambulance_access_instructions"] == "Synthetic ambulance gate"

    with SessionLocal.begin() as db:
        db.get(Patient, other_id).mission_id = mission_id
    split = mission()
    assert len(split["hospital_destinations"]) == 2
    assert split["hospital_nav_url"] is None

    assert coordinator.put(path, json={"entrance_latitude": None, "entrance_longitude": None}).status_code == 200
    choices = mission()["hospital_destinations"]
    fixture = next(item for item in choices if item["referral_id"] == own_referral_id)
    assert fixture["hospital_nav_url"].endswith("17.41,78.46")
