from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import or_, select

from .db import get_db
from .models import Ambulance, Mission, ResponderShift, User, now
from .security import audit, roles

router = APIRouter(prefix="/responder/shift", tags=["Responder shifts"])
responder = roles("responder")


class ShiftStart(BaseModel):
    ambulance_id: str


class ShiftReadiness(BaseModel):
    vehicle_ready: bool
    available: bool


def open_shift():
    return select(ResponderShift).where(ResponderShift.ended_at.is_(None))


def active_mission():
    return select(Mission.id).where(Mission.status.not_in(("completed", "cancelled"))).limit(1)


def own_shift(db, user_id):
    return db.scalar(open_shift().where(ResponderShift.responder_id == user_id))


def shift_response(shift, vehicle=None):
    if shift is None:
        return None
    return {
        "id": shift.id, "ambulance_id": shift.ambulance_id,
        "registration": vehicle.registration if vehicle else None,
        "started_at": shift.created_at, "ready_at": shift.ready_at,
        "available": shift.available, "ended_at": shift.ended_at,
    }


def check_shift_assignment(db, ambulance, user):
    """Respect enrolled responders' availability under existing resource locks."""
    assigned_shift = db.scalar(open_shift().where(ResponderShift.ambulance_id == ambulance.id))
    if assigned_shift and assigned_shift.responder_id != user.id:
        raise HTTPException(409, "The ambulance is reserved for another responder's open shift")

    latest = db.scalar(select(ResponderShift).where(ResponderShift.responder_id == user.id)
                       .order_by(ResponderShift.created_at.desc()).limit(1))
    if latest and (latest.ended_at is not None or not latest.available or latest.ambulance_id != ambulance.id):
        raise HTTPException(409, "Responder must be available on a ready shift with the selected vehicle")


@router.get("")
def get_shift(user=Depends(responder), db=Depends(get_db)):
    shift = own_shift(db, user.id)
    busy_vehicles = select(Mission.ambulance_id).where(Mission.status.not_in(("completed", "cancelled")))
    reserved_vehicles = select(ResponderShift.ambulance_id).where(ResponderShift.ended_at.is_(None))
    vehicles = db.scalars(select(Ambulance).where(
        Ambulance.organization_id == user.organization_id, Ambulance.active.is_(True),
        Ambulance.id.not_in(busy_vehicles), Ambulance.id.not_in(reserved_vehicles),
    ).order_by(Ambulance.registration))
    return {
        "shift": shift_response(shift, db.get(Ambulance, shift.ambulance_id)) if shift else None,
        "vehicles": [{"id": vehicle.id, "registration": vehicle.registration} for vehicle in vehicles],
    }


@router.post("/start")
def start_shift(data: ShiftStart, user=Depends(responder), db=Depends(get_db)):
    # Dispatch takes the same resource locks in this order.
    vehicle = db.scalar(select(Ambulance).where(Ambulance.id == data.ambulance_id).with_for_update())
    if not vehicle or vehicle.organization_id != user.organization_id or not vehicle.active:
        raise HTTPException(404, "Active ambulance not found in your organization")
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    current = own_shift(db, user.id)
    if current:
        if current.ambulance_id == vehicle.id:
            return shift_response(current, vehicle)
        raise HTTPException(409, "End your open shift before selecting a different vehicle")
    if db.scalar(open_shift().where(ResponderShift.ambulance_id == vehicle.id)):
        raise HTTPException(409, "This ambulance is already reserved for an open shift")
    if db.scalar(active_mission().where(or_(
        Mission.ambulance_id == vehicle.id, Mission.responder_id == user.id,
    ))):
        raise HTTPException(409, "Complete the active assignment before selecting a shift vehicle")
    shift = ResponderShift(responder_id=user.id, ambulance_id=vehicle.id)
    db.add(shift)
    db.flush()
    audit(db, "responder.shift_started", shift.id, user=user, ambulance_id=vehicle.id)
    db.commit()
    return shift_response(shift, vehicle)


@router.post("/readiness")
def update_readiness(data: ShiftReadiness, user=Depends(responder), db=Depends(get_db)):
    selected = own_shift(db, user.id)
    if selected is None:
        raise HTTPException(409, "Start a shift first")
    vehicle = db.scalar(select(Ambulance).where(Ambulance.id == selected.ambulance_id).with_for_update())
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    shift = own_shift(db, user.id)
    if shift is None or shift.id != selected.id:
        raise HTTPException(409, "Your shift changed. Reload the shift before updating readiness")
    db.refresh(shift)
    if data.available and (not data.vehicle_ready or not vehicle or not vehicle.active):
        raise HTTPException(409, "Confirm an active, ready vehicle before going available")
    shift.available = data.available
    shift.ready_at = (shift.ready_at or now()) if data.vehicle_ready else None
    audit(db, "responder.shift_readiness", shift.id, user=user, ready=data.vehicle_ready, available=data.available)
    db.commit()
    return shift_response(shift, vehicle)


@router.post("/end")
def end_shift(user=Depends(responder), db=Depends(get_db)):
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    shift = own_shift(db, user.id)
    if shift is None:
        return None
    if db.scalar(active_mission().where(Mission.responder_id == user.id)):
        raise HTTPException(409, "Complete or hand off your active assignment before ending your shift")
    shift.available = False
    shift.ended_at = now()
    audit(db, "responder.shift_ended", shift.id, user=user)
    db.commit()
    return shift_response(shift, db.get(Ambulance, shift.ambulance_id))


def dispatch_candidate_crews(db, ambulances) -> dict[str, str | None]:
    """Snapshot eligible crews for advisory ranking, with shift reservations enforced."""
    organization_ids = {vehicle.organization_id for vehicle in ambulances}
    if not organization_ids:
        return {}
    active = db.execute(
        select(Mission.ambulance_id, Mission.responder_id).where(
            Mission.status.not_in(("completed", "cancelled")),
        )
    ).all()
    busy_vehicles = {vehicle_id for vehicle_id, _ in active}
    busy_responders = {user_id for _, user_id in active}
    eligible_responders = {
        user.id: user for user in db.scalars(select(User).where(
            User.organization_id.in_(organization_ids), User.role == "responder",
            User.verified.is_(True), User.suspended.is_(False),
        ).order_by(User.id)) if user.id not in busy_responders
    }
    enrolled = set(db.scalars(select(ResponderShift.responder_id).where(
        ResponderShift.responder_id.in_(eligible_responders),
    ).distinct()))
    reservations = {shift.ambulance_id: shift for shift in db.scalars(open_shift().where(
        ResponderShift.ambulance_id.in_([vehicle.id for vehicle in ambulances]),
    ))}
    unpaired_orgs = {user.organization_id for user in eligible_responders.values() if user.id not in enrolled}

    candidates = {}
    for vehicle in ambulances:
        if not vehicle.active or vehicle.id in busy_vehicles:
            continue
        reserved = reservations.get(vehicle.id)
        if reserved is None:
            if vehicle.organization_id in unpaired_orgs:
                candidates[vehicle.id] = None
            continue
        user = eligible_responders.get(reserved.responder_id)
        if reserved.available and reserved.ready_at and user and user.organization_id == vehicle.organization_id:
            candidates[vehicle.id] = user.id
    return candidates
