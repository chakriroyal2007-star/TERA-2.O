from datetime import timedelta

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import Incident, User, now
from conftest import report


def test_only_the_verified_account_that_saved_a_case_can_recover_it(client, staff, authenticated):
    incident_id, code = report(client)
    with SessionLocal() as db:
        case_id = db.get(Incident, incident_id).case_id
    save = f"/api/v1/public/track/{code}/save-to-account"
    recover = "/api/v1/account/tracking/recover"
    listing = "/api/v1/account/tracking"
    owner = authenticated("citizen")
    other = authenticated("operator")
    body = {"case_id": case_id}

    assert client.post(save).status_code == 401
    assert owner.post(recover, json=body).status_code == 404
    with TestClient(app, cookies=owner.cookies) as without_csrf:
        assert without_csrf.post(save).status_code == 403
    assert owner.post(save).json() == {"status": "saved", "case_id": case_id}
    assert owner.post(save).status_code == 200
    assert other.post(save).status_code == 409
    assert other.post(recover, json=body).status_code == 404
    assert other.get(listing).json() == []
    listing_response = owner.get(listing)
    assert listing_response.headers["cache-control"] == "no-store"
    assert listing_response.json()[0]["case_id"] == case_id
    assert "tracking_code" not in listing_response.json()[0]

    with SessionLocal() as db:
        incident = db.get(Incident, incident_id)
        incident.tracking_expires_at = now() - timedelta(days=1)
        db.commit()
    assert client.get(f"/api/v1/public/track/{code}").status_code == 404
    new = owner.post(recover, json=body)
    assert new.status_code == 200, new.text
    assert new.headers["cache-control"] == "no-store"
    replacement = new.json()["tracking_code"]
    assert replacement != code
    assert client.get(f"/api/v1/public/track/{replacement}").json()["case_id"] == case_id

    with SessionLocal() as db:
        user = db.get(User, staff["citizen"])
        user.verified = False
        db.commit()
    assert owner.post(recover, json=body).status_code == 403
