from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from pydantic import BaseModel, Field

from .config import settings
from .db import get_db
from .models import Mission, Incident, ResponderNotification, ResponderNotificationOutbox, ResponderPushRegistration, User, now, uid
from .security import roles

router = APIRouter(prefix="/responder/notifications", tags=["Responder inbox"])
responder = roles("responder")


def enqueue_mission_notification(db, mission, kind):
    notification = ResponderNotification(id=uid(), responder_id=mission.responder_id, mission_id=mission.id, kind=kind)
    db.add(notification)
    config = settings()
    channels = []
    if not config.demo_mode:
        if config.responder_email_notifications:
            channels.append("email")
        if config.responder_push_notifications and db.get(ResponderPushRegistration, mission.responder_id):
            channels.append("push")
    if channels:
        db.flush()
        db.add_all([ResponderNotificationOutbox(notification_id=notification.id, channel=channel) for channel in channels])


class DeviceRegistration(BaseModel):
    token: str | None = Field(default=None, max_length=255, pattern=r"^(ExponentPushToken|ExpoPushToken)\[[A-Za-z0-9_-]+\]$")


@router.get("/device")
def device_status(request: Request, user=Depends(responder), db=Depends(get_db)):
    if not getattr(request.state, "native_responder_session_id", None):
        raise HTTPException(403, "Use the native responder app")
    config = settings()
    return {
        "available": config.responder_push_notifications and not config.demo_mode,
        "enabled": db.get(ResponderPushRegistration, user.id) is not None,
    }


@router.post("/device")
def set_device(data: DeviceRegistration, request: Request, user=Depends(responder), db=Depends(get_db)):
    session_id = getattr(request.state, "native_responder_session_id", None)
    if not session_id:
        raise HTTPException(403, "Use the native responder app")
    if data.token is None:
        db.execute(delete(ResponderPushRegistration).where(ResponderPushRegistration.responder_id == user.id))
        db.commit()
        return {"enabled": False}
    if not settings().responder_push_notifications or settings().demo_mode:
        raise HTTPException(503, "Responder push is unavailable")
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    db.merge(ResponderPushRegistration(responder_id=user.id, session_id=session_id, token=data.token))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "This device is registered to another account") from exc
    return {"enabled": True}


@router.get("")
def inbox(
    user=Depends(responder), db=Depends(get_db),
    offset: int = Query(0, ge=0), limit: int = Query(25, ge=1, le=100),
):
    owner = ResponderNotification.responder_id == user.id
    query = (select(ResponderNotification, Mission.status, Incident.case_id)
             .join(Mission, Mission.id == ResponderNotification.mission_id)
             .join(Incident, Incident.id == Mission.incident_id)
             .where(owner, Mission.responder_id == user.id))
    rows = db.execute(query.order_by(
        ResponderNotification.read_at.is_not(None), ResponderNotification.created_at.desc(),
        ResponderNotification.id.desc(),
    ).offset(offset).limit(limit))
    return {
        "unread_count": db.scalar(select(func.count()).select_from(ResponderNotification).where(
            owner, ResponderNotification.read_at.is_(None),
        )),
        "items": [{
            "id": item.id, "mission_id": item.mission_id, "case_id": case_id,
            "kind": item.kind, "mission_status": status,
            "created_at": item.created_at, "read_at": item.read_at,
        } for item, status, case_id in rows],
    }


@router.post("/{id}/read")
def mark_read(id: str, user=Depends(responder), db=Depends(get_db)):
    saved = db.scalar(update(ResponderNotification).where(
        ResponderNotification.id == id,
        ResponderNotification.responder_id == user.id,
    ).values(read_at=func.coalesce(ResponderNotification.read_at, now())).returning(
        ResponderNotification.read_at,
    ))
    if saved is None:
        raise HTTPException(404, "Notification not found")
    db.commit()
    return {"id": id, "read_at": saved}
