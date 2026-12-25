import smtplib
from datetime import timedelta

from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import ResponderNotificationOutbox as Delivery, now
from app.notification_worker import claim, finish, process_one
from conftest import dispatch, report, verify


def new_assignment(client, staff, authenticated):
    operator = authenticated("operator")
    incident_id, _ = report(client, description="Private patient fixture")
    verify(operator, incident_id)
    return dispatch(operator, incident_id, staff)


def test_outbox_disabled_by_default(client, staff, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "responder_email_notifications", False)
    new_assignment(client, staff, authenticated)
    assert process_one(sender=lambda *_args, **_kwargs: None) is False
    with SessionLocal() as db:
        assert db.scalar(select(Delivery.id)) is None


def test_email_outbox_retries_without_disclosing_incident_details(client, staff, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "responder_email_notifications", True)
    new_assignment(client, staff, authenticated)
    message_ids = []

    def provider(email, subject, body, *, message_id):
        assert email == "responder@example.com"
        assert "Private patient fixture" not in body
        assert "workspace" in subject
        message_ids.append(message_id)
        if len(message_ids) == 1:
            raise smtplib.SMTPDataError(451, b"fixture provider unavailable")

    assert process_one(provider) is True
    assert process_one(provider) is False
    with SessionLocal.begin() as db:
        row = db.scalar(select(Delivery))
        assert row.status == "retrying"
        assert row.attempts == 1
        assert row.available_at > now()
        row.available_at = now() - timedelta(seconds=1)
    assert process_one(provider) is True
    assert process_one(provider) is False
    assert len(set(message_ids)) == 1
    with SessionLocal() as db:
        row = db.scalar(select(Delivery))
        assert row.status == "submitted"
        assert row.last_result == "smtp_accepted" and row.submitted_at is not None
        assert row.attempts == 2


def test_expired_lease_recovery_never_lets_an_old_claim_overwrite_new_state(client, staff, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "responder_email_notifications", True)
    new_assignment(client, staff, authenticated)
    job_id, first_token = claim()
    assert claim() is None
    with SessionLocal.begin() as db:
        db.get(Delivery, job_id).claimed_until = now() - timedelta(seconds=1)

    recovered_id, current_token = claim()
    assert recovered_id == job_id and current_token != first_token
    finish(job_id, first_token, "failed", "fixture_stale_claim")
    with SessionLocal() as db:
        row = db.get(Delivery, job_id)
        assert row.status == "processing" and row.claim_token == current_token
    finish(job_id, current_token, "submitted", "fixture_result")
    with SessionLocal() as db:
        assert db.get(Delivery, job_id).status == "submitted"


def test_worker_skips_a_notice_already_read(client, staff, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "responder_email_notifications", True)
    new_assignment(client, staff, authenticated)
    responder = authenticated("responder")
    inbox = "/api/v1/responder/notifications"
    notification = responder.get(inbox).json()["items"][0]
    assert responder.post(f"{inbox}/{notification['id']}/read").status_code == 200

    def no_delivery(*_args, **_kwargs):
        raise AssertionError("Reading the notice should suppress the pending email")

    assert process_one(no_delivery) is True
    with SessionLocal() as db:
        assert db.scalar(select(Delivery)).status == "skipped"


def test_push_native_opt_in_receipt_and_logout(client, staff, authenticated, monkeypatch):
    from app.models import ResponderPushRegistration
    from app.push_delivery import process_push, process_receipt

    monkeypatch.setattr(settings(), "responder_email_notifications", False)
    monkeypatch.setattr(settings(), "responder_push_notifications", True)
    web = authenticated("responder")
    device_path = "/api/v1/responder/notifications/device"
    token = "ExponentPushToken[synthetic_device]"
    assert web.post(device_path, json={"token": token}).status_code == 403
    login = client.post("/api/v1/auth/responder/login", json={
        "email": "responder@example.com", "password": "test-passphrase-123",
    })
    assert login.status_code == 200, login.text
    native = {"Authorization": "Bearer " + login.json()["access_token"]}
    assert client.post(device_path, headers=native, json={"token": token}).json() == {"enabled": True}
    assert client.get(device_path, headers=native).json() == {"available": True, "enabled": True}

    new_assignment(client, staff, authenticated)
    operations = []

    def provider(operation, payload):
        operations.append(operation)
        if operation == "send":
            assert payload == {
                "to": token, "title": "TERA responder workspace update",
                "body": "Open TERA to review your responder inbox.", "ttl": 300, "channelId": "tera-responder",
            }
            return {"status": "ok", "id": "synthetic-receipt"}
        assert operation == "getReceipts"
        assert payload == {"ids": ["synthetic-receipt"]}
        return {"synthetic-receipt": {"status": "ok"}}

    assert process_push(provider)
    assert not process_receipt(provider)
    with SessionLocal.begin() as db:
        row = db.scalar(select(Delivery))
        assert row.channel == "push" and row.last_result == "expo_accepted"
        row.available_at = now() - timedelta(seconds=1)
    assert process_receipt(provider)
    assert operations == ["send", "getReceipts"]
    with SessionLocal() as db:
        assert db.scalar(select(Delivery)).last_result == "push_service_accepted"
    assert client.post("/api/v1/auth/responder/logout", headers=native).status_code == 204
    with SessionLocal() as db:
        assert db.scalar(select(ResponderPushRegistration)) is None
