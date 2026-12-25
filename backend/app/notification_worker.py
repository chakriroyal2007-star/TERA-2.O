"""Process the responder email outbox with short transactions and leased delivery."""

import logging
import smtplib
import time
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import and_, or_, select, update

from .config import settings
from .db import SessionLocal
from .models import Incident, Mission, ResponderNotification, ResponderNotificationOutbox as Delivery, User, now, uid
from .security import send_email

from .worker_status import WorkerHeartbeat

logger = logging.getLogger(__name__)
MAX_ATTEMPTS = 5
LEASE_TIME = timedelta(minutes=2)
MAX_AGE = timedelta(minutes=30)


def claim(channel="email"):
    current = now()
    with SessionLocal.begin() as db:
        row = db.scalar(select(Delivery).where(
            Delivery.channel == channel,
            or_(
                and_(Delivery.status.in_(("queued", "retrying")), Delivery.available_at <= current),
                and_(Delivery.status == "processing", Delivery.claimed_until <= current),
            ),
        ).order_by(Delivery.available_at, Delivery.created_at, Delivery.id)
          .limit(1).with_for_update(skip_locked=True))
        if row is None:
            return None

        if row.attempts >= MAX_ATTEMPTS:
            row.status = "failed"
            row.last_result = "retry_limit_after_worker_interruption"
            row.claim_token = None
            row.claimed_until = None
            return (row.id, None)

        token = uid()
        row.status = "processing"
        row.attempts += 1
        row.claim_token = token
        row.claimed_until = current + LEASE_TIME
        return (row.id, token)


def finish(delivery_id, token, status, result, delay=None, receipt_id=None):
    current = now()
    values = {
        "status": status, "last_result": result,
        "claim_token": None, "claimed_until": None,
    }
    if delay is not None:
        values["available_at"] = current + delay
    if status == "submitted":
        values["submitted_at"] = current
        values["provider_receipt_id"] = receipt_id
    with SessionLocal.begin() as db:
        db.execute(update(Delivery).where(
            Delivery.id == delivery_id, Delivery.status == "processing", Delivery.claim_token == token,
        ).values(**values))


def process_one(sender=send_email) -> bool:
    config = settings()
    if not config.responder_email_notifications or config.demo_mode:
        return False
    job = claim()
    if job is None:
        return False
    delivery_id, token = job
    if token is None:
        return True

    with SessionLocal() as db:
        delivery = db.get(Delivery, delivery_id)
        if delivery.claim_token != token or delivery.claimed_until <= now():
            return True
        notification = db.get(ResponderNotification, delivery.notification_id)
        mission = db.get(Mission, notification.mission_id)
        incident = db.get(Incident, mission.incident_id) if mission else None
        recipient = db.get(User, notification.responder_id)
        attempts = delivery.attempts
        is_assignment = notification.kind in ("assignment", "replacement_assignment")
        skip = (
            notification.read_at is not None or now() - notification.created_at >= MAX_AGE
            or not recipient or recipient.suspended or not recipient.verified or recipient.role != "responder"
            or recipient.organization_id is None or not mission or mission.responder_id != recipient.id
            or not incident or incident.organization_id != recipient.organization_id
            or (is_assignment and mission.status != "assigned")
        )
        email = recipient.email if recipient else None

    if skip or not email:
        finish(delivery_id, token, "skipped", "no_longer_eligible")
        return True

    domain = urlsplit(config.public_url).hostname or "tera.local"
    try:
        sender(email, "TERA responder workspace update",
               "Open the TERA responder workspace to review your mission inbox.",
               message_id=f"<responder-notification-{delivery_id}@{domain}>")
    except smtplib.SMTPRecipientsRefused as exc:
        permanent = bool(exc.recipients) and all(code >= 500 for code, _ in exc.recipients.values())
        if permanent:
            finish(delivery_id, token, "failed", "recipient_refused")
            return True
        finish_after_failure(delivery_id, token, attempts, "recipient_temporarily_refused")
    except smtplib.SMTPResponseException as exc:
        if exc.smtp_code >= 500:
            finish(delivery_id, token, "failed", "provider_rejected")
        else:
            finish_after_failure(delivery_id, token, attempts, "provider_temporarily_unavailable")
    except (OSError, smtplib.SMTPException):
        finish_after_failure(delivery_id, token, attempts, "transport_outcome_unconfirmed")
    else:
        finish(delivery_id, token, "submitted", "smtp_accepted")
    return True


def finish_after_failure(delivery_id, token, attempts, result):
    if attempts >= MAX_ATTEMPTS:
        finish(delivery_id, token, "failed", result)
    else:
        finish(delivery_id, token, "retrying", result, timedelta(seconds=30 * 2 ** (attempts - 1)))


def main():
    logging.basicConfig(level=logging.INFO)
    from .push_delivery import process_push, process_receipt

    config = settings()
    if config.demo_mode or not (config.responder_email_notifications or config.responder_push_notifications):
        logger.info("Responder notification worker disabled")
        return
    logger.info("Responder notification worker started")
    heartbeat = WorkerHeartbeat("responder_email")
    while True:
        try:
            email_processed = process_one()
            push_processed = process_push()
            receipt_processed = process_receipt()
            heartbeat.publish("running")
            if not (email_processed or push_processed or receipt_processed):
                time.sleep(5)
        except Exception as exc:
            heartbeat.publish("error")
            logger.error("Responder outbox processing error: %s", type(exc).__name__)
            time.sleep(5)


if __name__ == "__main__":
    main()
