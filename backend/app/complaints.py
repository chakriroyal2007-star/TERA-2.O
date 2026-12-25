from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from .db import get_db
from .models import Incident, ServiceComplaint, now
from .security import audit, limited, roles

router = APIRouter(tags=["Service complaints"])
ComplaintStatus = Literal["submitted", "in_review", "resolved"]
Category = Literal["reporting", "dispatch", "hospital", "accessibility", "other"]


def verified_citizen(user=Depends(roles("citizen"))):
    if not user.verified:
        raise HTTPException(403, "Verify your email to use service complaints")
    return user


class Submission(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    request_id: UUID
    category: Category
    description: str = Field(min_length=15, max_length=2000)
    case_id: str | None = Field(default=None, min_length=1, max_length=64)


class Review(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    expected_status: ComplaintStatus
    status: Literal["in_review", "resolved"]
    reply: str | None = Field(default=None, min_length=10, max_length=1500)


def view(complaint, case_id):
    return {
        "id": complaint.id, "case_id": case_id, "category": complaint.category,
        "description": complaint.description, "status": complaint.status,
        "reply": complaint.reply, "created_at": complaint.created_at, "updated_at": complaint.updated_at,
    }


def complaint_page(db, response, query, offset, limit):
    response.headers["Cache-Control"] = "no-store"
    rows = db.execute(query.order_by(ServiceComplaint.created_at.desc(), ServiceComplaint.id.desc())
                      .offset(offset).limit(limit + 1)).all()
    return {"items": [view(*row) for row in rows[:limit]], "has_more": len(rows) > limit}


@router.get("/account/complaints")
def citizen_complaints(response: Response, user=Depends(verified_citizen), db=Depends(get_db),
                       offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=50)):
    query = select(ServiceComplaint, Incident.case_id).outerjoin(Incident).where(ServiceComplaint.citizen_id == user.id)
    return complaint_page(db, response, query, offset, limit)


@router.post("/account/complaints", status_code=201)
def submit_complaint(data: Submission, response: Response, user=Depends(verified_citizen), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    incident = None
    if data.case_id:
        incident = db.scalar(select(Incident).where(
            Incident.case_id == data.case_id.upper(), Incident.tracking_owner_id == user.id,
        ))
        if not incident:
            raise HTTPException(404, "Saved case not found")
    incident_id = incident.id if incident else None
    case_id = incident.case_id if incident else None
    key = select(ServiceComplaint).where(
        ServiceComplaint.citizen_id == user.id, ServiceComplaint.request_id == str(data.request_id),
    )
    existing = db.scalar(key)
    if not existing:
        limited("complaints:" + user.id, 10, 3600)
        complaint = ServiceComplaint(
            citizen_id=user.id, incident_id=incident_id, request_id=str(data.request_id),
            category=data.category, description=data.description,
        )
        db.add(complaint)
        try:
            db.flush()
            audit(db, "complaint.submitted", complaint.id, user, category=data.category)
            db.commit()
            return view(complaint, case_id)
        except IntegrityError:
            db.rollback()
            existing = db.scalar(key)
            if not existing:
                raise
    if (existing.category, existing.description, existing.incident_id) != (data.category, data.description, incident_id):
        raise HTTPException(409, "This submission was already used for another complaint")
    response.status_code = 200
    return view(existing, case_id)


@router.get("/admin/complaints")
def admin_complaints(response: Response, status: ComplaintStatus | None = None,
                     user=Depends(roles("admin")), db=Depends(get_db),
                     offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=50)):
    query = select(ServiceComplaint, Incident.case_id).outerjoin(Incident)
    if status:
        query = query.where(ServiceComplaint.status == status)
    return complaint_page(db, response, query, offset, limit)


@router.post("/admin/complaints/{id}/review")
def review_complaint(id: str, data: Review, response: Response, user=Depends(roles("admin")), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    complaint = db.scalar(select(ServiceComplaint).where(ServiceComplaint.id == id).with_for_update())
    if not complaint:
        raise HTTPException(404, "Complaint not found")
    transitions = {"submitted": "in_review", "in_review": "resolved"}
    if complaint.status != data.expected_status or transitions.get(complaint.status) != data.status:
        raise HTTPException(409, "Complaint changed. Refresh the queue before updating it.")
    if data.status == "resolved" and not data.reply:
        raise HTTPException(422, "Enter a response for the citizen before resolving")
    if data.status == "in_review" and data.reply:
        raise HTTPException(422, "Send the response when resolving the complaint")
    complaint.status = data.status
    complaint.reply = data.reply
    complaint.updated_at = now()
    audit(db, "complaint." + data.status, id, user)
    case_id = db.scalar(select(Incident.case_id).where(Incident.id == complaint.incident_id)) if complaint.incident_id else None
    db.commit()
    return view(complaint, case_id)
