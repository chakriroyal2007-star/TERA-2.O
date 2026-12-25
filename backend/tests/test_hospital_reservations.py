from datetime import timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Capacity, CapacityHistory, Referral, Reservation, now
from app.reservation_worker import expire_due_reservations
from conftest import dispatch, report, verify


def accepted_referral(client, staff, authenticated):
    operator, hospital = authenticated("operator"), authenticated("hospital")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    mission = dispatch(operator, incident_id, staff)
    url = f"/api/v1/incidents/{incident_id}/referrals"
    referral = operator.post(url, json={"capacity_id": staff["capacity"]})
    assert referral.status_code == 201, referral.text
    referral_id = referral.json()["id"]
    path = f"/api/v1/referrals/{referral_id}"
    decision = hospital.post(path + "/decision", json={"accept": True, "reason": "Fixture capacity"})
    assert decision.status_code == 200, decision.text
    return path, referral_id, mission


def set_deadline(referral_id, deadline):
    with SessionLocal.begin() as db:
        reservation = db.scalar(select(Reservation).where(Reservation.referral_id == referral_id))
        reservation.expires_at = deadline


def test_expiry_releases_once_and_stops_navigation(client, staff, authenticated):
    hospital = authenticated("hospital")
    path, referral_id, mission_id = accepted_referral(client, staff, authenticated)
    set_deadline(referral_id, now() - timedelta(seconds=1))
    missions = authenticated("responder").get("/api/v1/missions").json()
    mission = next(item for item in missions if item["id"] == mission_id)
    assert mission["hospital_destinations"][0]["reservation_deadline_passed"]
    assert mission["hospital_nav_url"] is None
    assert hospital.post(path + "/arrival").status_code == 409

    assert expire_due_reservations() == 1
    assert expire_due_reservations() == 0
    with SessionLocal() as db:
        assert db.get(Referral, referral_id).status == "expired"
        assert db.get(Capacity, staff["capacity"]).reserved == 0
        assert db.scalar(select(Reservation.status).where(Reservation.referral_id == referral_id)) == "expired"
        assert db.scalar(select(CapacityHistory.id).where(CapacityHistory.reason == "Reservation expired"))
    assert hospital.post(path + "/reservation/renew", json={"reason": "Fixture renewal"}).status_code == 409


def test_renew_arrive_and_convert_to_occupied(client, staff, authenticated):
    hospital = authenticated("hospital")
    path, referral_id, _ = accepted_referral(client, staff, authenticated)
    old = now() + timedelta(minutes=1)
    set_deadline(referral_id, old)
    renewed = hospital.post(path + "/reservation/renew", json={"reason": "Fixture journey delayed"})
    assert renewed.status_code == 200, renewed.text
    with SessionLocal() as db:
        assert db.scalar(select(Reservation.expires_at).where(Reservation.referral_id == referral_id)) > old

    assert hospital.post(path + "/arrival").status_code == 200
    assert hospital.post(path + "/reservation/cancel", json={"reason": "Fixture cancel"}).status_code == 409
    # Even an old deadline must not cause the worker to release arrived patients.
    set_deadline(referral_id, now() - timedelta(seconds=1))
    assert expire_due_reservations() == 0
    set_deadline(referral_id, None)
    assert hospital.post(path + "/handover").status_code == 200
    with SessionLocal() as db:
        capacity = db.get(Capacity, staff["capacity"])
        assert (capacity.reserved, capacity.occupied) == (0, 1)


def test_cancellation_releases_capacity_without_arrival(client, staff, authenticated):
    hospital, operator = authenticated("hospital"), authenticated("operator")
    path, referral_id, _ = accepted_referral(client, staff, authenticated)
    cancellation = {"reason": "Fixture capacity released"}
    assert operator.post(path + "/reservation/cancel", json=cancellation).status_code == 403
    assert hospital.post(path + "/reservation/cancel", json=cancellation).json()["status"] == "cancelled"
    assert hospital.post(path + "/reservation/cancel", json=cancellation).status_code == 409
    with SessionLocal() as db:
        assert db.get(Capacity, staff["capacity"]).reserved == 0
        assert db.scalar(select(Reservation.status).where(Reservation.referral_id == referral_id)) == "cancelled"


def test_dispatch_follows_expired_bed_until_replacement_accepted(client, staff, authenticated):
    operator, hospital, responder = (authenticated(role) for role in ("operator", "hospital", "responder"))
    outsider = authenticated("outsider")
    path, referral_id, mission_id = accepted_referral(client, staff, authenticated)
    progress = f"/api/v1/missions/{mission_id}/progress"
    for status in ("acknowledged", "en_route", "on_scene", "transporting"):
        moved = responder.post(progress, json={"status": status})
        assert moved.status_code == 200, moved.text

    alerts = "/api/v1/operations/acknowledgements"

    def reservation_alerts(actor):
        response = actor.get(alerts)
        assert response.status_code == 200, response.text
        return [item for item in response.json() if item["kind"].startswith("reservation_")]

    assert reservation_alerts(operator) == []
    set_deadline(referral_id, now() - timedelta(seconds=1))
    reminder = reservation_alerts(operator)
    assert len(reminder) == 1
    assert reminder[0]["referral_id"] == referral_id
    assert reminder[0]["kind"] == "reservation_expired"
    assert reminder[0]["transport_in_progress"] is True
    assert reminder[0]["replacement_pending"] is False
    assert reservation_alerts(outsider) == []

    assert expire_due_reservations() == 1
    assert len(reservation_alerts(operator)) == 1
    replacement = operator.post(f"/api/v1/incidents/{reminder[0]['incident_id']}/referrals",
                                json={"capacity_id": staff["capacity"]})
    assert replacement.status_code == 201, replacement.text
    assert reservation_alerts(operator)[0]["replacement_pending"] is True

    accepted = hospital.post(f"/api/v1/referrals/{replacement.json()['id']}/decision",
                             json={"accept": True, "reason": "Fixture replacement confirmed"})
    assert accepted.status_code == 200, accepted.text
    assert reservation_alerts(operator) == []

    cancelled = hospital.post(f"/api/v1/referrals/{replacement.json()['id']}/reservation/cancel",
                              json={"reason": "Fixture release"})
    assert cancelled.status_code == 200
    latest = reservation_alerts(operator)
    assert len(latest) == 1 and latest[0]["kind"] == "reservation_cancelled"
    assert latest[0]["referral_id"] == replacement.json()["id"]


def test_replacement_for_one_patient_does_not_hide_another_patients_alert(client, staff, authenticated):
    operator = authenticated("operator")
    hospital = authenticated("hospital")
    with SessionLocal.begin() as db:
        db.get(Capacity, staff["capacity"]).total = 2
    incident_id, _ = report(client)
    verify(operator, incident_id)
    patients = []
    for name in ("Fixture patient A", "Fixture patient B"):
        registered = operator.post(f"/api/v1/incidents/{incident_id}/patients", json={"name": name})
        assert registered.status_code == 201, registered.text
        patients.append(registered.json()["id"])

    url = f"/api/v1/incidents/{incident_id}/referrals"

    def place(patient):
        referral = operator.post(url, json={"patient_id": patient, "capacity_id": staff["capacity"]})
        assert referral.status_code == 201, referral.text
        path = f"/api/v1/referrals/{referral.json()['id']}"
        assert hospital.post(path + "/decision", json={"accept": True, "reason": "Fixture confirmed"}).status_code == 200
        return path

    for patient in patients:
        path = place(patient)
        assert hospital.post(path + "/reservation/cancel", json={"reason": "Fixture cancellation"}).status_code == 200

    def affected():
        alerts = operator.get("/api/v1/operations/acknowledgements").json()
        return {item["patient_name"] for item in alerts if item["kind"] == "reservation_cancelled"}

    assert affected() == {"Fixture patient A", "Fixture patient B"}
    place(patients[0])
    assert affected() == {"Fixture patient B"}


def test_private_tracking_publishes_confirmed_hospitals_and_withholds_expired_destinations(client, staff, authenticated):
    operator, hospital = authenticated("operator"), authenticated("hospital")
    with SessionLocal.begin() as db:
        db.get(Capacity, staff["capacity"]).total = 2
    incident_id, code = report(client)
    verify(operator, incident_id)
    public_path = f"/api/v1/public/track/{code}"
    private_details = ("Synthetic patient name", "Sensitive operating note")

    def make_referral(name):
        patient = operator.post(f"/api/v1/incidents/{incident_id}/patients", json={"name": name}).json()
        result = operator.post(f"/api/v1/incidents/{incident_id}/referrals", json={
            "patient_id": patient["id"], "capacity_id": staff["capacity"],
        })
        assert result.status_code == 201, result.text
        return result.json()["id"]

    first = make_referral(private_details[0])
    second = make_referral("Second synthetic person")
    initial = client.get(public_path).json()["hospital_coordination"]
    assert initial == {"destinations": [], "awaiting_response": True, "needs_confirmation": False}

    for referral_id in (first, second):
        accepted = hospital.post(f"/api/v1/referrals/{referral_id}/decision",
                                 json={"accept": True, "reason": private_details[1]})
        assert accepted.status_code == 200, accepted.text
    confirmed = client.get(public_path)
    block = confirmed.json()["hospital_coordination"]
    assert block["awaiting_response"] is False
    assert len(block["destinations"]) == 1
    assert block["destinations"][0]["status"] == "accepted"
    assert set(block["destinations"][0]) == {"name", "city", "status"}
    assert all(value not in confirmed.text for value in (*private_details, first, second))

    set_deadline(first, now() - timedelta(seconds=1))
    updated = client.get(public_path).json()["hospital_coordination"]
    assert updated["needs_confirmation"] is True
    assert len(updated["destinations"]) == 1

    assert hospital.post(f"/api/v1/referrals/{second}/arrival").status_code == 200
    assert client.get(public_path).json()["hospital_coordination"]["destinations"][0]["status"] == "arrived"
    assert hospital.post(f"/api/v1/referrals/{second}/handover").status_code == 200
    assert client.get(public_path).json()["hospital_coordination"]["destinations"][0]["status"] == "handed_over"

    share = client.post(public_path + "/shares").json()
    shared = client.post("/api/v1/public/shared-tracking", json={"token": share["token"]})
    assert "hospital_coordination" not in shared.json()
