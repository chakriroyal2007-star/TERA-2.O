"""Account-owned check-ins and short-lived links for trusted contacts."""
import hmac
from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select

from .config import settings
from .db import get_db
from .models import SafetyCheckIn, User, now
from .security import current, digest, limited
from .workflow import Location

router = APIRouter()


class CheckInCreate(Location):
    request_key: UUID
    recipient: EmailStr
    minutes: int = Field(ge=5, le=720)


class ContactLink(BaseModel):
    id: UUID
    token: str = Field(pattern=r"^[0-9a-f]{64}$")


def verified_account(user=Depends(current)):
    if not user.verified:
        raise HTTPException(403, "Verify your email before setting up safety check-ins")
    return user


def delivery_enabled():
    config = settings()
    return config.safety_check_in_enabled and not config.demo_mode


def contact_token(id):
    return digest("safety-check-in-contact:" + id)


def view(row):
    return {
        "id": row.id, "recipient": row.recipient, "status": row.status,
        "deadline": row.deadline, "location_at": row.location_at,
        "shared_until": row.shared_until,
    }


def own_check_in(db, id, user):
    row = db.scalar(select(SafetyCheckIn).where(
        SafetyCheckIn.id == str(id), SafetyCheckIn.user_id == user.id,
    ).with_for_update())
    if not row:
        raise HTTPException(404, "Check-in not found")
    return row


@router.get("/account/safety-check-ins")
def list_check_ins(response: Response, user=Depends(verified_account), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    rows = db.scalars(select(SafetyCheckIn).where(SafetyCheckIn.user_id == user.id)
                     .order_by(SafetyCheckIn.created_at.desc(), SafetyCheckIn.id.desc()).limit(20))
    return {"enabled": delivery_enabled(), "check_ins": [view(row) for row in rows]}


@router.post("/account/safety-check-ins", status_code=201)
def create_check_in(data: CheckInCreate, user=Depends(verified_account), db=Depends(get_db)):
    if not delivery_enabled():
        raise HTTPException(503, "Trusted-contact emailing is unavailable on this deployment")
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    existing = db.scalar(select(SafetyCheckIn).where(
        SafetyCheckIn.user_id == user.id, SafetyCheckIn.request_key == str(data.request_key),
    ))
    if existing:
        return view(existing)
    if db.scalar(select(SafetyCheckIn.id).where(
        SafetyCheckIn.user_id == user.id, SafetyCheckIn.status == "active",
    ).limit(1)):
        raise HTTPException(409, "Finish or cancel your active check-in first")
    limited("check-in-user:" + user.id, 8, 86400)
    limited("check-in-recipient:" + digest(data.recipient.lower()), 12, 86400)
    timestamp = now()
    deadline = timestamp + timedelta(minutes=data.minutes)
    row = SafetyCheckIn(
        user_id=user.id, request_key=str(data.request_key), recipient=data.recipient,
        deadline=deadline, next_attempt=deadline, reminder_at=deadline - timedelta(minutes=2), latitude=data.latitude, longitude=data.longitude,
        location_at=timestamp if data.latitude is not None else None,
    )
    db.add(row)
    db.commit()
    return view(row)


@router.put("/account/safety-check-ins/{id}/location")
def update_check_in_location(id: UUID, data: Location, user=Depends(verified_account), db=Depends(get_db)):
    row = own_check_in(db, id, user)
    if row.status != "active" or now() >= row.deadline:
        raise HTTPException(409, "This check-in no longer accepts location changes")
    row.latitude, row.longitude = data.latitude, data.longitude
    row.location_at = now() if data.latitude is not None else None
    db.commit()
    return view(row)


@router.post("/account/safety-check-ins/{id}/{action}")
def finish_check_in(id: UUID, action: str, user=Depends(verified_account), db=Depends(get_db)):
    if action not in ("safe", "cancel"):
        raise HTTPException(404, "Unknown check-in action")
    row = own_check_in(db, id, user)
    if row.status not in ("safe", "cancelled"):
        row.status = "safe" if action == "safe" else "cancelled"
        row.latitude = row.longitude = row.location_at = row.shared_until = None
        db.commit()
    return view(row)


@router.post("/public/safety-contact")
def resolve_contact(data: ContactLink, request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    limited("safety-contact:" + (request.client.host if request.client else "unknown"), 60, 60)
    id = str(data.id)
    row = db.get(SafetyCheckIn, id) if hmac.compare_digest(contact_token(id), data.token) else None
    if not row or row.status not in ("sending", "retrying", "submitted") or not row.shared_until or row.shared_until <= now():
        raise HTTPException(404, "This check-in link is unavailable or has expired")
    owner = db.get(User, row.user_id)
    if not owner or owner.suspended:
        raise HTTPException(404, "This check-in link is unavailable or has expired")
    return {
        "name": owner.name, "deadline": row.deadline,
        "location_at": row.location_at, "latitude": row.latitude, "longitude": row.longitude,
    }
