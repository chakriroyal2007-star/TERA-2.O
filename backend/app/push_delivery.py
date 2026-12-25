"""Deliver generic responder inbox notices through Expo and reconcile receipts."""

from datetime import timedelta

import httpx
from sqlalchemy import delete, select

from .config import settings
from .db import SessionLocal
from .models import Incident, Mission, ResponderNotification, ResponderNotificationOutbox as Delivery
from .models import ResponderPushRegistration, User, now
from .notification_worker import MAX_AGE, claim, finish, finish_after_failure

EXPO_ENDPOINT = "https://exp.host/--/api/v2/push"


def expo_request(operation, payload):
    secret = settings().expo_push_access_token
    headers = {"Authorization": "Bearer " + secret} if secret else {}
    response = httpx.post(f"{EXPO_ENDPOINT}/{operation}", json=payload, headers=headers, timeout=10)
    response.raise_for_status()
    return response.json()["data"]


def process_push(provider=expo_request):
    config = settings()
    if config.demo_mode or not config.responder_push_notifications:
        return False
    job = claim("push")
    if job is None:
        return False
    delivery_id, claim_token = job
    if claim_token is None:
        return True
    with SessionLocal() as db:
        delivery = db.get(Delivery, delivery_id)
        if delivery.claim_token != claim_token or delivery.claimed_until <= now():
            return True
        attempts = delivery.attempts
        note = db.get(ResponderNotification, delivery.notification_id)
        user = db.get(User, note.responder_id)
        mission = db.get(Mission, note.mission_id)
        incident = db.get(Incident, mission.incident_id) if mission else None
        device = db.get(ResponderPushRegistration, note.responder_id)
        push_token = device.token if device else None
        allowed = (
            push_token and not note.read_at and now() - note.created_at < MAX_AGE
            and user and user.role == "responder" and user.verified and not user.suspended
            and mission and mission.responder_id == user.id
            and incident and user.organization_id and incident.organization_id == user.organization_id
            and (note.kind not in ("assignment", "replacement_assignment") or mission.status == "assigned")
        )
        responder_id = note.responder_id

    if not allowed:
        finish(delivery_id, claim_token, "skipped", "no_longer_eligible")
        return True

    try:
        ticket = provider("send", {
            "to": push_token, "title": "TERA responder workspace update",
            "body": "Open TERA to review your responder inbox.", "ttl": 300,
            "channelId": "tera-responder",
        })
        if not isinstance(ticket, dict):
            raise ValueError("Unexpected push ticket")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 429 or exc.response.status_code >= 500:
            finish_after_failure(delivery_id, claim_token, attempts, "expo_temporarily_unavailable")
        else:
            finish(delivery_id, claim_token, "failed", "expo_rejected")
        return True
    except (httpx.RequestError, KeyError, ValueError, TypeError):
        finish_after_failure(delivery_id, claim_token, attempts, "expo_outcome_unconfirmed")
        return True

    ticket_id = ticket.get("id")
    error = (ticket.get("details") or {}).get("error")
    if ticket.get("status") == "ok" and isinstance(ticket_id, str) and 0 < len(ticket_id) <= 128:
        finish(delivery_id, claim_token, "submitted", "expo_accepted", timedelta(minutes=15), ticket_id)
    elif error == "MessageRateExceeded":
        finish_after_failure(delivery_id, claim_token, attempts, "expo_rate_limited")
    elif error == "DeviceNotRegistered":
        with SessionLocal.begin() as db:
            db.execute(delete(ResponderPushRegistration).where(
                ResponderPushRegistration.responder_id == responder_id, ResponderPushRegistration.token == push_token,
            ))
        finish(delivery_id, claim_token, "failed", "device_unregistered")
    else:
        finish(delivery_id, claim_token, "failed", "expo_rejected")
    return True


def process_receipt(provider=expo_request):
    config = settings()
    if config.demo_mode or not config.responder_push_notifications:
        return False
    current = now()
    with SessionLocal.begin() as db:
        row = db.scalar(select(Delivery).where(
            Delivery.channel == "push", Delivery.status == "submitted", Delivery.last_result == "expo_accepted",
            Delivery.available_at <= current,
        ).order_by(Delivery.available_at).with_for_update(skip_locked=True).limit(1))
        if row is None:
            return False
        if row.submitted_at + timedelta(hours=24) <= current:
            row.last_result = "receipt_unavailable"
            return True
        row.available_at = current + timedelta(minutes=5)
        delivery_id, receipt_id = row.id, row.provider_receipt_id

    try:
        outcome = provider("getReceipts", {"ids": [receipt_id]}).get(receipt_id)
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return True
    if isinstance(outcome, dict) and outcome.get("status") in ("ok", "error"):
        with SessionLocal.begin() as db:
            row = db.get(Delivery, delivery_id)
            if row and row.last_result == "expo_accepted" and row.provider_receipt_id == receipt_id:
                accepted = outcome["status"] == "ok"
                row.last_result = "push_service_accepted" if accepted else "push_receipt_rejected"
                if not accepted:
                    row.status = "failed"
    return True
