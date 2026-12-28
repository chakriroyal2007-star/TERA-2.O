"""Non-emergency hazard intake and scoped staff triage."""
from math import asin, cos, radians, sin, sqrt
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .db import get_db
from .evidence import validate_evidence_payload
from .models import Organization, RoadHazard, now
from .security import audit, limited, roles

router = APIRouter()
Category = Literal["poor_lighting", "damaged_signal", "flooding", "road_damage", "blocked_access", "other"]
staff = roles("admin", "operator")
TRANSITIONS = {"reported": "verified", "verified": "assigned", "assigned": "fixed"}


def milestone(status):
    return {"status": status, "at": now().isoformat()}


def staff_view(row, photo):
    return {
        "id": row.id, "category": row.category, "description": row.description,
        "latitude": row.latitude, "longitude": row.longitude, "status": row.status,
        "organization_id": row.organization_id, "duplicate_of": row.duplicate_of,
        "history": row.history, "has_photo": photo,
    }


def staff_scope(user):
    if user.role == "admin":
        return True
    if not user.organization_id:
        raise HTTPException(403, "An organization is required")
    return RoadHazard.organization_id == user.organization_id


def distance_m(first, second):
    lat1, lat2 = radians(first.latitude), radians(second.latitude)
    dlat = lat2 - lat1
    dlon = radians(second.longitude - first.longitude)
    hav = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 12_742_000 * asin(sqrt(min(1, hav)))


@router.post("/public/hazards", status_code=201)
async def report_hazard(
    request: Request, response: Response, request_key: UUID = Form(...),
    category: Category = Form(...), description: str = Form(..., min_length=5, max_length=1000),
    latitude: float = Form(..., ge=-90, le=90), longitude: float = Form(..., ge=-180, le=180),
    photo: UploadFile | None = File(None), db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    address = request.client.host if request.client else "unknown"
    limited("road-hazard:" + address, 12, 3600)
    key = str(request_key)
    existing = db.scalar(select(RoadHazard).where(RoadHazard.request_key == key))
    if existing:
        return {"status": existing.status}
    description = description.strip()
    if len(description) < 5:
        raise HTTPException(422, "Describe the obstacle or unsafe condition")
    picture = None
    if photo:
        if photo.content_type not in ("image/jpeg", "image/png", "image/webp"):
            raise HTTPException(415, "Choose a JPEG, PNG or WebP photo")
        raw = await photo.read(4 * 1024 * 1024 + 1)
        if len(raw) > 4 * 1024 * 1024:
            raise HTTPException(413, "Hazard photos must be 4 MB or smaller")
        picture, _ = validate_evidence_payload(photo.filename or "hazard", photo.content_type, raw)
        if len(picture) > 4 * 1024 * 1024:
            raise HTTPException(413, "Hazard photos must be 4 MB or smaller")
    db.add(RoadHazard(request_key=key, category=category, description=description,
                      latitude=latitude, longitude=longitude, photo=picture, history=[milestone("reported")]))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(RoadHazard).where(RoadHazard.request_key == key))
        if existing is None:
            raise
        return {"status": existing.status}
    return {"status": "reported"}


class HazardReference(BaseModel):
    request_key: UUID


@router.post("/public/hazards/status")
def hazard_status(data: HazardReference, request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    limited("road-hazard-status:" + (request.client.host if request.client else "unknown"), 60, 60)
    row = db.scalar(select(RoadHazard).where(RoadHazard.request_key == str(data.request_key)))
    if not row:
        raise HTTPException(404, "Hazard report not found")
    grouped = bool(row.duplicate_of)
    if grouped:
        row = db.get(RoadHazard, row.duplicate_of)
    return {"category": row.category, "status": row.status, "history": row.history, "grouped": grouped}


@router.get("/operations/hazards")
def list_hazards(response: Response, offset: int = Query(0, ge=0), user=Depends(staff), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    rows = db.execute(select(RoadHazard, RoadHazard.photo.is_not(None))
                      .where(staff_scope(user)).order_by(RoadHazard.created_at.desc(), RoadHazard.id)
                      .offset(offset).limit(51)).all()
    organizations = db.scalars(select(Organization).order_by(Organization.name)) if user.role == "admin" else []
    return {
        "items": [staff_view(row, photo) for row, photo in rows[:50]],
        "has_more": len(rows) > 50,
        "organizations": [{"id": org.id, "name": org.name} for org in organizations],
    }


@router.get("/operations/hazards/{hazard_id}/photo")
def hazard_photo(hazard_id: UUID, user=Depends(staff), db=Depends(get_db)):
    image = db.scalar(select(RoadHazard.photo).where(RoadHazard.id == str(hazard_id), staff_scope(user)))
    if not image:
        raise HTTPException(404, "Photo unavailable")
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


class HazardUpdate(BaseModel):
    action: Literal["verified", "assigned", "fixed", "duplicate"]
    organization_id: UUID | None = None
    duplicate_of: UUID | None = None


@router.post("/operations/hazards/{hazard_id}")
def update_hazard(hazard_id: UUID, data: HazardUpdate, user=Depends(staff), db=Depends(get_db)):
    source = str(hazard_id)
    related = str(data.duplicate_of) if data.duplicate_of else None
    ids = [source, related] if data.action == "duplicate" and related else [source]
    rows = {row.id: row for row in db.scalars(select(RoadHazard).where(
        RoadHazard.id.in_(ids), staff_scope(user),
    ).order_by(RoadHazard.id).with_for_update())}
    row = rows.get(source)
    if not row:
        raise HTTPException(404, "Hazard report not found")
    if data.action == "duplicate":
        target = rows.get(related)
        if (row.status not in ("reported", "verified") or not target or target.id == source
                or target.duplicate_of or target.status not in ("verified", "assigned", "fixed")
                or row.category != target.category or distance_m(row, target) > 150
                or db.scalar(select(RoadHazard.id).where(RoadHazard.duplicate_of == row.id).limit(1))):
            raise HTTPException(409, "Choose a verified report in the same category within 150 metres")
        row.duplicate_of = target.id
    else:
        if TRANSITIONS.get(row.status) != data.action:
            raise HTTPException(409, "That status change is unavailable")
        if data.action == "assigned":
            if user.role != "admin":
                raise HTTPException(403, "A coordinator must assign the responsible organization")
            organization = db.get(Organization, str(data.organization_id))
            if not organization:
                raise HTTPException(422, "Select a participating organization")
            row.organization_id = organization.id
    row.status = data.action
    row.history = [*row.history, milestone(data.action)]
    audit(db, "road_hazard." + data.action, row.id, user)
    db.commit()
    return {"status": row.status}
