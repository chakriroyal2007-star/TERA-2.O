from conftest import report, verify


def on_scene_mission(client, staff, authenticated, patient_count=1):
    operator, responder = authenticated("operator"), authenticated("responder")
    incident_id, code = report(client)
    verify(operator, incident_id)
    patients = []
    for number in range(patient_count):
        added = operator.post(f"/api/v1/incidents/{incident_id}/patients", json={"name": f"Fixture patient {number}"})
        assert added.status_code == 201
        patients.append(added.json()["id"])
    dispatched = operator.post(f"/api/v1/incidents/{incident_id}/dispatch", json={
        "ambulance_id": staff["ambulance"], "responder_id": staff["responder"], "patient_ids": patients,
    })
    assert dispatched.status_code == 201, dispatched.text
    mission_id = dispatched.json()["id"]
    for status in ("acknowledged", "en_route", "on_scene"):
        moved = responder.post(f"/api/v1/missions/{mission_id}/progress", json={"status": status})
        assert moved.status_code == 200, moved.text
    return incident_id, code, mission_id, patients


def test_documented_non_transport_allows_closure_without_fabricating_handover(client, staff, authenticated):
    operator, responder = authenticated("operator"), authenticated("responder")
    incident_id, tracking_code, mission_id, [patient_id] = on_scene_mission(client, staff, authenticated)
    incident = f"/api/v1/incidents/{incident_id}"
    outcome = f"{incident}/patients/{patient_id}/no-transport"
    complete = f"/api/v1/missions/{mission_id}/complete-without-transport"
    decision = {"reason": "Private fixture field decision"}

    assert responder.post(complete).status_code == 409
    assert responder.post(outcome, json=decision).status_code == 403
    assert operator.post(outcome, json=decision).json()["arrival_status"] == "no_transport_required"
    assert operator.post(outcome, json=decision).status_code == 200
    assert operator.post(outcome, json={"reason": "A different decision"}).status_code == 409
    assert operator.post(incident + "/referrals", json={"patient_id": patient_id, "capacity_id": staff["capacity"]}).status_code == 409
    assert operator.post(incident + "/close", json={"text": "Synthetic closure"}).status_code == 409
    snapshot = next(item for item in responder.get("/api/v1/missions").json() if item["id"] == mission_id)
    assert snapshot["can_complete_without_transport"] is True

    complete_response = responder.post(complete)
    assert complete_response.status_code == 200, complete_response.text
    assert complete_response.json()["status"] == "completed"
    assert responder.post(complete).status_code == 200
    closed = operator.post(incident + "/close", json={"text": "All fixture outcomes documented"})
    assert closed.status_code == 200, closed.text
    public = client.get(f"/api/v1/public/track/{tracking_code}")
    assert "Private fixture field decision" not in public.text
    assert all(event["kind"] != "referral.handed_over" for event in public.json()["timeline"])


def test_mixed_patient_outcomes_keep_transport_referral_requirements(client, staff, authenticated):
    operator, responder, hospital = (authenticated(role) for role in ("operator", "responder", "hospital"))
    incident_id, _, mission_id, [first, second] = on_scene_mission(client, staff, authenticated, patient_count=2)
    incident = f"/api/v1/incidents/{incident_id}"
    outcome = f"{incident}/patients/{first}/no-transport"
    progress = f"/api/v1/missions/{mission_id}/progress"
    complete = f"/api/v1/missions/{mission_id}/complete-without-transport"
    assert operator.post(outcome, json={"reason": "Synthetic no transport decision"}).status_code == 200
    assert responder.post(complete).status_code == 409
    assert responder.post(progress, json={"status": "transporting"}).status_code == 409

    requested = operator.post(incident + "/referrals", json={"patient_id": second, "capacity_id": staff["capacity"]})
    assert requested.status_code == 201, requested.text
    referral = f"/api/v1/referrals/{requested.json()['id']}"
    assert operator.post(f"{incident}/patients/{second}/no-transport", json={"reason": "Conflicting decision"}).status_code == 409
    assert hospital.post(referral + "/decision", json={"accept": True, "reason": "Fixture accepted"}).status_code == 200
    for status in ("transporting", "handover"):
        moved = responder.post(progress, json={"status": status})
        assert moved.status_code == 200, moved.text
    assert responder.post(progress, json={"status": "completed"}).status_code == 409
    assert hospital.post(referral + "/handover").status_code == 200
    assert responder.post(progress, json={"status": "completed"}).status_code == 200
    assert operator.post(incident + "/close", json={"text": "Both fixture outcomes documented"}).status_code == 200


def test_supervisor_can_correct_only_the_displayed_on_scene_outcome(client, staff, authenticated):
    from sqlalchemy import select
    from app.db import SessionLocal
    from app.models import Audit

    operator, admin, responder = (authenticated(role) for role in ("operator", "admin", "responder"))
    incident_id, tracking_code, mission_id, [patient_id] = on_scene_mission(client, staff, authenticated)
    url = f"/api/v1/incidents/{incident_id}/patients/{patient_id}/no-transport"
    private_reason = "Private fixture original outcome"
    correction_reason = "Private fixture supervisor correction"
    initial = operator.post(url, json={"reason": private_reason}).json()
    data = {"reason": correction_reason, "expected_recorded_at": initial["non_transport_recorded_at"]}
    assert operator.post(url + "/correct", json=data).status_code == 403
    undone = admin.post(url + "/correct", json=data)
    assert undone.status_code == 200, undone.text
    assert undone.json()["arrival_status"] == "pending"
    assert undone.json()["non_transport_recorded_at"] is None
    assert responder.post(f"/api/v1/missions/{mission_id}/complete-without-transport").status_code == 409
    with SessionLocal() as db:
        audit = db.scalar(select(Audit).where(
            Audit.target == patient_id, Audit.action == "patient.non_transport_correction_details",
        ))
        assert audit.actor_id == staff["admin"]
        assert audit.details["original_reason"] == private_reason
        assert audit.details["correction_reason"] == correction_reason
        assert audit.details["original_recorded_by_id"] == staff["operator"]

    updated = operator.post(url, json={"reason": "Synthetic reassessment"}).json()
    assert admin.post(url + "/correct", json=data).status_code == 409
    assert responder.post(f"/api/v1/missions/{mission_id}/complete-without-transport").status_code == 200
    assert admin.post(url + "/correct", json={
        "reason": correction_reason, "expected_recorded_at": updated["non_transport_recorded_at"],
    }).status_code == 409
    tracking = client.get(f"/api/v1/public/track/{tracking_code}")
    assert private_reason not in tracking.text
    assert correction_reason not in tracking.text
