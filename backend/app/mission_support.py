from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import case, select

from .db import get_db
from .models import Incident, Mission, MissionSupportRequest, now
from .security import roles
from .workflow import get_incident, record

router = APIRouter(tags=["Mission support"])

Message = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]


class SupportRequest(BaseModel):
    client_request_id: UUID
    kind: Literal["backup", "delay", "breakdown"]
    details: Message


class SupportReview(BaseModel):
    status: Literal["acknowledged", "resolved"]
    resolution: Message | None = None


def mission_and_incident(db, mission_id, user, lock=False):
    mission = db.get(Mission, mission_id)
    if not mission or (user.role == "responder" and mission.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    incident = get_incident(db, mission.incident_id, user, lock)
    if lock:
        mission = db.scalar(select(Mission).where(Mission.id == mission_id).with_for_update()
                            .execution_options(populate_existing=True))
        if not mission or (user.role == "responder" and mission.responder_id != user.id):
            raise HTTPException(404, "Mission not found")
    return mission, incident


def response(item):
    return {
        "id": item.id, "mission_id": item.mission_id, "kind": item.kind, "details": item.details,
        "status": item.status, "created_at": item.created_at, "acknowledged_at": item.acknowledged_at,
        "resolved_at": item.resolved_at, "resolution": item.resolution,
    }


@router.get("/missions/{id}/support")
def list_support(id: str, user=Depends(roles("operator", "admin", "responder")), db=Depends(get_db)):
    mission_and_incident(db, id, user)
    items = db.scalars(select(MissionSupportRequest).where(MissionSupportRequest.mission_id == id)
                      .order_by(case((MissionSupportRequest.status == "resolved", 1), else_=0),
                                MissionSupportRequest.created_at.desc()).limit(50))
    return [response(item) for item in items]


@router.post("/missions/{id}/support", status_code=201)
def create_support(id: str, data: SupportRequest, user=Depends(roles("responder")), db=Depends(get_db)):
    mission, incident = mission_and_incident(db, id, user, lock=True)
    key = str(data.client_request_id)
    existing = db.scalar(select(MissionSupportRequest).where(
        MissionSupportRequest.mission_id == mission.id, MissionSupportRequest.client_request_id == key,
    ))
    if existing:
        if (existing.responder_id, existing.kind, existing.details) != (user.id, data.kind, data.details):
            raise HTTPException(409, "The request ID was already used for a different report")
        return response(existing)
    if mission.status in ("completed", "cancelled"):
        raise HTTPException(409, "An active mission is required")
    if db.scalar(select(MissionSupportRequest.id).where(
        MissionSupportRequest.mission_id == mission.id, MissionSupportRequest.kind == data.kind,
        MissionSupportRequest.status != "resolved",
    )):
        raise HTTPException(409, "Dispatch already has an open request of this type")

    item = MissionSupportRequest(
        mission_id=mission.id, responder_id=user.id, client_request_id=key, kind=data.kind, details=data.details,
    )
    db.add(item)
    db.flush()
    record(db, "mission.support_requested", incident, user, mission_id=id, support_id=item.id, support_kind=item.kind)
    db.commit()
    return response(item)


@router.post("/missions/{id}/support/{support_id}/review")
def review_support(
    id: str, support_id: str, data: SupportReview, user=Depends(roles("operator", "admin")), db=Depends(get_db),
):
    _, incident = mission_and_incident(db, id, user, lock=True)
    item = db.scalar(select(MissionSupportRequest).where(
        MissionSupportRequest.mission_id == id, MissionSupportRequest.id == support_id,
    ))
    if item is None:
        raise HTTPException(404, "Support request not found")
    if item.status == data.status and item.resolution == data.resolution:
        return response(item)
    if item.status == "pending" and data.status == "acknowledged" and data.resolution is None:
        item.acknowledged_at = now()
        item.acknowledged_by = user.id
    elif item.status == "acknowledged" and data.status == "resolved" and data.resolution:
        item.resolved_at = now()
        item.resolved_by = user.id
        item.resolution = data.resolution
    else:
        raise HTTPException(409, "Acknowledge first, then resolve with a note")
    item.status = data.status
    record(db, "mission.support_" + data.status, incident, user, mission_id=id, support_id=item.id, support_kind=item.kind)
    db.commit()
    return response(item)



@router.get("/dispatch/mission-support")
def dispatch_queue(user=Depends(roles("operator", "admin")), db=Depends(get_db)):
    query = (select(MissionSupportRequest, Incident.case_id)
             .join(Mission, Mission.id == MissionSupportRequest.mission_id)
             .join(Incident, Incident.id == Mission.incident_id)
             .where(MissionSupportRequest.status != "resolved"))
    if user.role != "admin":
        query = query.where(Incident.organization_id == user.organization_id)
    rows = db.execute(query.order_by(
        case((MissionSupportRequest.status == "pending", 0), else_=1),
        MissionSupportRequest.created_at,
    ).limit(100))
    return [{**response(item), "case_id": case_id} for item, case_id in rows]
