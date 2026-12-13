from app.db import SessionLocal
from app.models import User


def test_hospital_registration_requires_review_and_scopes_profile(staff, authenticated):
    with SessionLocal() as db:
        coordinator_record = db.get(User, staff["hospital"])
        coordinator_record.hospital_id = None
        db.commit()
    coordinator = authenticated("hospital")
    admin = authenticated("admin")
    assert coordinator.get("/api/v1/hospital/profile").json() == {"registered": False}
    assert coordinator.post("/api/v1/auth/set-hospital", json={"hospital_id": staff["hospital_id"]}).status_code == 403

    payload = {
        "name": "Test Emergency Hospital", "hospital_type": "Private", "reg_identifier": "TEST-REG-01",
        "address": "1 Test Road", "city": "Test City", "state": "Test State", "postal_code": "100001",
        "latitude": 12.5, "longitude": 77.5, "emergency_phone": "+911234567890",
        "departments": [{"name": "Emergency", "dept_type": "Emergency"}],
        "capacities": [{"department": "Emergency", "kind": "Emergency Bed", "total": 3, "occupied": 0, "out_of_service": 0}],
        "capabilities": ["Emergency trauma support"], "auto_approve": True,
    }
    created = coordinator.post("/api/v1/hospital/onboard", json=payload)
    assert created.status_code == 200, created.text
    hospital_id = created.json()["hospital"]["id"]
    assert created.json()["hospital"]["verification_status"] == "Submitted"
    assert all(item["id"] != hospital_id for item in coordinator.get("/api/v1/public/hospitals").json())
    assert admin.post(f"/api/v1/admin/hospitals/{hospital_id}/verify?action=approve").status_code == 200
    assert any(item["id"] == hospital_id for item in coordinator.get("/api/v1/public/hospitals").json())
    profile = coordinator.get("/api/v1/hospital/profile").json()
    assert profile["hospital"]["id"] == hospital_id
    assert coordinator.get(f"/api/v1/hospital/profile?hospital_id={staff['hospital_id']}").status_code == 403


def test_vehicle_and_responder_require_verification_and_shift(staff, authenticated):
    admin = authenticated("admin")
    responder = authenticated("responder")
    vehicle = admin.post("/api/v1/ambulances", json={
        "organization_id": staff["organization"], "registration": "TEST-AMB-01",
        "vehicle_type": "Basic Life Support (BLS)", "patient_capacity": 1,
        "operating_region": "Test City", "vehicle_document_ref": "private/vehicle/test-01",
    })
    assert vehicle.status_code == 201, vehicle.text
    vehicle_id = vehicle.json()["id"]
    assert vehicle.json()["verification_status"] == "Submitted"
    assert admin.patch(f"/api/v1/ambulances/{vehicle_id}", json={"active": True}).status_code == 409
    assert admin.post(f"/api/v1/admin/ambulances/{vehicle_id}/verify", json={"action": "approve"}).status_code == 200
    assert admin.patch(f"/api/v1/ambulances/{vehicle_id}", json={"active": True}).status_code == 200
    assert responder.post("/api/v1/responder/shift/start", json={"ambulance_id": vehicle_id}).status_code == 409
    profile = responder.post("/api/v1/responder/profile", json={
        "license_ref": "DL-TEST-01", "document_ref": "private/responder/test-01", "certifications": ["BLS"],
    })
    assert profile.status_code == 200, profile.text
    assert admin.post(f"/api/v1/admin/responders/{staff['responder']}/verify", json={"action": "approve"}).status_code == 200
    shift = responder.post("/api/v1/responder/shift/start", json={"ambulance_id": vehicle_id})
    assert shift.status_code == 200, shift.text
    assert responder.post("/api/v1/responder/shift/start", json={"ambulance_id": vehicle_id}).status_code == 409
    listed = admin.get("/api/v1/ambulances").json()
    assert next(item for item in listed if item["id"] == vehicle_id)["available"] is True
    assert responder.post("/api/v1/responder/shift/end").status_code == 200
    assert responder.get("/api/v1/responder/profile").json()["shift"] is None
