"""Deliver overdue check-ins without relying on an open browser."""
import smtplib
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import select, update

from .config import settings
from .db import SessionLocal
from .models import SafetyCheckIn, User, now
from .safety_checkins import contact_token, delivery_enabled
from .security import send_email

MAX_ATTEMPTS = 4


def process_safety_check_in(sender=send_email):
    if not delivery_enabled():
        return False
    with SessionLocal.begin() as db:
        current = now()
        row = db.scalar(select(SafetyCheckIn).where(
            SafetyCheckIn.status.in_(("active", "sending", "retrying")),
            SafetyCheckIn.next_attempt <= current,
        ).order_by(SafetyCheckIn.next_attempt, SafetyCheckIn.id).limit(1).with_for_update(skip_locked=True))
        if not row:
            return False
        owner = db.get(User, row.user_id)
        if not owner or not owner.verified or owner.suspended or row.attempts >= MAX_ATTEMPTS or current >= row.deadline + timedelta(hours=2):
            row.status = "failed"
            row.latitude = row.longitude = row.location_at = row.shared_until = None
            return True
        row.attempts += 1
        row.status = "sending"
        row.shared_until = row.deadline + timedelta(hours=2)
        row.next_attempt = current + timedelta(minutes=5)
        id, attempts, recipient = row.id, row.attempts, row.recipient

    origin = settings().public_url.rstrip("/")
    url = f"{origin}/safety/contact#{id}.{contact_token(id)}"
    body = (
        "Someone who chose you as a trusted contact missed their TERA safety check-in. "
        "Try contacting them directly. If you believe there is immediate danger, use your local emergency service.\n\n"
        f"Open this private link for the latest available information: {url}\n"
        "Please do not forward this link."
    )
    try:
        sender(recipient, "TERA safety check-in missed", body,
               message_id=f"<safety-check-in-{id}@{urlsplit(origin).hostname or 'tera.local'}>")
    except (OSError, smtplib.SMTPException):
        values = {"status": "retrying", "next_attempt": now() + timedelta(seconds=30 * attempts)}
        if attempts >= MAX_ATTEMPTS:
            values = {"status": "failed", "latitude": None, "longitude": None, "location_at": None, "shared_until": None}
    else:
        values = {"status": "submitted"}
    with SessionLocal.begin() as db:
        db.execute(update(SafetyCheckIn).where(
            SafetyCheckIn.id == id, SafetyCheckIn.status == "sending", SafetyCheckIn.attempts == attempts,
        ).values(**values))
    return True


def clear_expired_locations():
    with SessionLocal.begin() as db:
        db.execute(update(SafetyCheckIn).where(
            SafetyCheckIn.shared_until <= now(), SafetyCheckIn.latitude.is_not(None),
        ).values(latitude=None, longitude=None, location_at=None))



def process_safety_reminder(sender=send_email):
    if not delivery_enabled():
        return False
    with SessionLocal.begin() as db:
        current = now()
        row = db.scalar(select(SafetyCheckIn).where(
            SafetyCheckIn.status == "active", SafetyCheckIn.reminder_at <= current,
            SafetyCheckIn.deadline > current,
        ).order_by(SafetyCheckIn.reminder_at, SafetyCheckIn.id).limit(1).with_for_update(skip_locked=True))
        if not row:
            return False
        owner = db.get(User, row.user_id)
        if not owner or not owner.verified or owner.suspended or row.reminder_attempts >= 3:
            row.reminder_at = None
            return True
        row.reminder_attempts += 1
        row.reminder_at = current + timedelta(seconds=30)
        id, attempts, recipient = row.id, row.reminder_attempts, owner.email

    origin = settings().public_url.rstrip("/")
    try:
        sender(recipient, "Your TERA safety check-in is due soon",
               f"If you are safe, check in from your TERA workspace: {origin}/app/citizen/check-ins",
               message_id=f"<safety-reminder-{id}@{urlsplit(origin).hostname or 'tera.local'}>")
    except (OSError, smtplib.SMTPException):
        return True
    with SessionLocal.begin() as db:
        db.execute(update(SafetyCheckIn).where(
            SafetyCheckIn.id == id, SafetyCheckIn.status == "active", SafetyCheckIn.reminder_attempts == attempts,
        ).values(reminder_at=None))
    return True
