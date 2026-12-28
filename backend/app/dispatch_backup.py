"""Email a configured backup desk when a staffed case lacks acknowledgement."""
import smtplib
from datetime import timedelta
from urllib.parse import urlsplit

from sqlalchemy import exists, func, select, update
from sqlalchemy.exc import IntegrityError

from .config import settings
from .db import SessionLocal
from .models import DispatchBackupAlert, Incident, Mission, Organization, now
from .security import send_email
from .workflow import DISPATCH_TERMINAL_STATES, staffed_coverage_organizations

INTAKE = "intake"
MAX_ATTEMPTS = 4


def backup_recipient(db, incident):
    if (not incident or incident.status in DISPATCH_TERMINAL_STATES or (incident.case_id or "").startswith("DEMO-")
            or incident.intake_coverage != "covered" or incident.latitude is None or incident.longitude is None):
        return None
    desks = settings().dispatch_backup_desks or {}
    staffed = staffed_coverage_organizations(db, incident.latitude, incident.longitude, incident.category)
    if incident.organization_id:
        organization = db.get(Organization, incident.organization_id)
        if organization and organization.name in staffed:
            return desks.get(organization.name)
    elif len(staffed) == 1:
        return desks.get(staffed[0])
    return None


def enqueue(db, incident_id, trigger):
    try:
        with db.begin_nested():
            db.add(DispatchBackupAlert(incident_id=incident_id, trigger=trigger))
    except IntegrityError:
        if not db.scalar(select(DispatchBackupAlert.id).where(
            DispatchBackupAlert.incident_id == incident_id, DispatchBackupAlert.trigger == trigger,
        )):
            raise


def queue_backup_alerts():
    config = settings()
    if config.demo_mode or not config.dispatch_backup_desks:
        return
    current = now()
    acknowledgement_due = current - timedelta(minutes=config.dispatch_owner_acknowledgement_minutes)
    crew_due = current - timedelta(minutes=config.crew_acknowledgement_minutes)
    with SessionLocal.begin() as db:
        intake = db.scalars(select(Incident).where(
            Incident.status.in_(("reported", "submitted", "pending_verification")),
            Incident.intake_coverage == "covered", Incident.dispatch_owner_id.is_(None),
            Incident.created_at.between(current - timedelta(hours=2), acknowledgement_due),
            ~exists(select(DispatchBackupAlert.id).where(
                DispatchBackupAlert.incident_id == Incident.id, DispatchBackupAlert.trigger == INTAKE,
            )),
        ).order_by(Incident.created_at.desc()).limit(25).with_for_update(skip_locked=True)).all()
        for incident in intake:
            if backup_recipient(db, incident):
                enqueue(db, incident.id, INTAKE)

        since = func.coalesce(Mission.dispatched_at, Mission.created_at)
        missions = db.execute(select(Mission, Incident).join(Incident, Mission.incident_id == Incident.id).where(
            Mission.status == "assigned", Incident.intake_coverage == "covered",
            Incident.status.not_in(DISPATCH_TERMINAL_STATES),
            since.between(current - timedelta(hours=2), crew_due),
            ~exists(select(DispatchBackupAlert.id).where(
                DispatchBackupAlert.incident_id == Incident.id, DispatchBackupAlert.trigger == Mission.id,
            )),
        ).order_by(since.desc()).limit(25).with_for_update(of=Mission, skip_locked=True)).all()
        for mission, incident in missions:
            if backup_recipient(db, incident):
                enqueue(db, incident.id, mission.id)


def process_backup_alert(sender=send_email):
    config = settings()
    if config.demo_mode or not config.dispatch_backup_desks:
        return False
    with SessionLocal.begin() as db:
        current = now()
        row = db.scalar(select(DispatchBackupAlert).where(
            DispatchBackupAlert.status.in_(("queued", "sending", "retrying")),
            DispatchBackupAlert.next_attempt <= current,
        ).order_by(DispatchBackupAlert.next_attempt, DispatchBackupAlert.id).limit(1).with_for_update(skip_locked=True))
        if not row:
            return False
        incident = db.get(Incident, row.incident_id)
        recipient = backup_recipient(db, incident)
        if row.trigger == INTAKE:
            pending = incident and not incident.dispatch_owner_id and incident.status in ("reported", "submitted", "pending_verification")
        else:
            mission = db.get(Mission, row.trigger)
            pending = mission and mission.status == "assigned"
        if not recipient or not pending or current - row.created_at >= timedelta(hours=2):
            row.status = "skipped"
            return True
        if row.attempts >= MAX_ATTEMPTS:
            row.status = "failed"
            return True
        row.status = "sending"
        row.attempts += 1
        row.next_attempt = current + timedelta(minutes=5)
        id, attempts, case_id = row.id, row.attempts, incident.case_id

    origin = config.public_url.rstrip("/")
    try:
        sender(
            recipient, "TERA backup desk follow-up required",
            f"Case {case_id} is awaiting an acknowledgement. Review Dispatch follow-up in {origin}/app and use your agreed fallback procedure.",
            message_id=f"<dispatch-backup-{id}@{urlsplit(origin).hostname or 'tera.local'}>",
        )
    except (OSError, smtplib.SMTPException):
        status = "failed" if attempts >= MAX_ATTEMPTS else "retrying"
    else:
        status = "submitted"
    with SessionLocal.begin() as db:
        db.execute(update(DispatchBackupAlert).where(
            DispatchBackupAlert.id == id, DispatchBackupAlert.status == "sending", DispatchBackupAlert.attempts == attempts,
        ).values(status=status, next_attempt=now() + timedelta(seconds=30 * attempts)))
    return True
