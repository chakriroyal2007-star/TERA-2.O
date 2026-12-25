from datetime import datetime, timedelta, timezone
from uuid import uuid4

from app.db import SessionLocal
from app.models import Incident, now
from conftest import report


def test_rotation_invalidates_old_code_and_retries_with_the_same_request_key(client):
    idempotency_key = str(uuid4())
    payload = {
        "category": "medical",
        "description": "Synthetic tracking rotation fixture",
        "address": "Synthetic entrance",
        "idempotency_key": idempotency_key,
    }
    intake = client.post("/api/v1/public/incidents", json=payload)
    assert intake.status_code == 201
    code = intake.json()["tracking_code"]
    path = f"/api/v1/public/track/{code}"
    key = {"request_key": str(uuid4())}
    previous_expiry = datetime.fromisoformat(client.get(path).json()["tracking_expires_at"])
    rotation = client.post(path + "/rotate", json=key)
    assert rotation.status_code == 200, rotation.text
    replacement = rotation.json()["tracking_code"]
    assert replacement != code
    expiry = datetime.fromisoformat(rotation.json()["expires_at"])
    assert expiry >= previous_expiry
    assert expiry > datetime.now(timezone.utc) + timedelta(days=29)
    assert rotation.headers["cache-control"] == "no-store"

    retry = client.post(path + "/rotate", json=key)
    assert retry.json()["tracking_code"] == replacement
    assert client.post(path + "/rotate", json={"request_key": str(uuid4())}).status_code == 404
    assert client.get(path).status_code == 404
    assert client.post(path + "/notes", json={"text": "Blocked synthetic update"}).status_code == 404
    assert client.get(path + "/report").status_code == 404
    assert client.get(path + "/shares").status_code == 404
    assert client.post("/api/v1/public/incidents", json=payload).status_code == 409

    new_path = f"/api/v1/public/track/{replacement}"
    assert client.get(new_path).json()["status"] == "reported"
    assert client.post(new_path + "/notes", json={"text": "Allowed synthetic update"}).status_code == 200


def test_expired_private_tracking_code_does_not_allow_updates_or_rotation(client):
    incident_id, code = report(client)
    with SessionLocal() as db:
        incident = db.get(Incident, incident_id)
        incident.tracking_expires_at = now() - timedelta(seconds=1)
        db.commit()
    path = f"/api/v1/public/track/{code}"
    assert client.get(path).status_code == 404
    assert client.post(path + "/rotate", json={"request_key": str(uuid4())}).status_code == 404
    assert client.post(path + "/notes", json={"text": "Blocked synthetic update"}).status_code == 404
