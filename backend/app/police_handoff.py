"""Operator-reviewed handoff to an authorized police coordination gateway."""
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from .config import settings
from .db import get_db
from .models import PoliceHandoff, now
from .security import limited, roles
from .workflow import get_incident, haversine, record

router = APIRouter()
dispatch = roles("operator", "admin")
active_statuses = {"verified", "dispatched", "active", "en_route", "on_scene", "transporting", "handover", "hospital_handover"}


class HandoffRequest(BaseModel):
    station_id: str | None = Field(default=None, max_length=64)
    summary: str | None = Field(default=None, min_length=10, max_length=2000)
    acknowledgement_id: str | None = Field(default=None, min_length=2, max_length=160)


def eligible_stations(incident):
    if incident.latitude is None or incident.longitude is None or not incident.organization_id:
        return []
    candidates = []
    for station in settings().police_stations:
        if station.organization_id != incident.organization_id:
            continue
        distance = haversine(incident.latitude, incident.longitude, station.latitude, station.longitude)
        if distance <= station.coverage_km:
            candidates.append((distance, station.id, station))
    return [station for _, _, station in sorted(candidates, key=lambda item: (item[0], item[1]))]


def station_view(station):
    return {"id": station.id, "name": station.name, "phone": station.phone}


def has_gateway():
    config = settings()
    try:
        url = urlsplit(config.police_gateway_url)
        return bool(url.scheme == "https" and url.hostname and not url.username and not url.password
                    and not url.fragment and config.police_gateway_token.strip())
    except ValueError:
        return False


def format_handoff(handoff):
    if not handoff:
        return None
    return {
        "status": handoff.status, "payload": handoff.payload,
        "acknowledgement_id": handoff.acknowledgement_id, "acknowledged_at": handoff.acknowledged_at,
    }


@router.get("/incidents/{id}/police-handoff")
def get_handoff(id: str, response: Response, user=Depends(dispatch), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    incident = get_incident(db, id, user)
    stations = [station_view(station) for station in eligible_stations(incident)]
    handoff = db.scalar(select(PoliceHandoff).where(PoliceHandoff.incident_id == incident.id))
    return {
        "station": stations[0] if stations else None,
        "candidates": stations,
        "can_prepare": incident.status in active_statuses and incident.organization_id is not None,
        "has_exact_pin": incident.latitude is not None and incident.longitude is not None,
        "gateway_configured": has_gateway(),
        "handoff": format_handoff(handoff),
    }


@router.post("/incidents/{id}/police-handoff")
async def send_handoff(id: str, data: HandoffRequest, response: Response, user=Depends(dispatch), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    limited("police-handoff:" + user.id, 30, 3600)
    incident = get_incident(db, id, user, lock=True)
    handoff = db.scalar(select(PoliceHandoff).where(PoliceHandoff.incident_id == incident.id))
    if handoff and handoff.acknowledgement_id:
        return format_handoff(handoff)
    if not incident.organization_id:
        raise HTTPException(409, "Verify and claim this report before preparing a police handoff")
    if incident.status not in active_statuses and not (handoff and data.acknowledgement_id):
        raise HTTPException(409, "Police handoff requires a verified active case")
    if not handoff:
        if incident.latitude is None or incident.longitude is None:
            raise HTTPException(409, "Confirm the exact incident pin before preparing a police handoff")
        station = next((candidate for candidate in eligible_stations(incident) if candidate.id == data.station_id), None)
        if data.station_id and not station:
            raise HTTPException(409, "This station no longer covers the pin. Review the recipient or call the control room.")
        summary = (data.summary or "").strip()
        if len(summary) < 10:
            raise HTTPException(422, "Enter a verified summary for police")
        handoff = PoliceHandoff(incident_id=incident.id, status="prepared", payload={
            "case_id": incident.case_id,
            "category": incident.category,
            "priority": incident.priority,
            "reported_at": incident.created_at.isoformat(),
            "address": incident.address,
            "latitude": incident.latitude,
            "longitude": incident.longitude,
            "people_needing_assistance": incident.casualties_count,
            "verified_summary": summary,
            "station": station_view(station) if station else None,
        })
        db.add(handoff)
        record(db, "police.handoff_prepared", incident, user, station_id=station.id if station else None)
        db.commit()
    else:
        db.commit()

    handoff = db.scalar(select(PoliceHandoff).where(PoliceHandoff.incident_id == incident.id).with_for_update())
    if handoff.acknowledgement_id:
        return format_handoff(handoff)
    acknowledgement = (data.acknowledgement_id or "").strip()
    if data.acknowledgement_id and len(acknowledgement) < 2:
        raise HTTPException(422, "Enter the reference or name supplied by police")
    saved_station = handoff.payload["station"]
    station_is_eligible = saved_station and any(station.id == saved_station["id"] for station in eligible_stations(incident))
    if not acknowledgement and has_gateway() and station_is_eligible:
        if incident.status not in active_statuses:
            raise HTTPException(409, "The case is no longer active. Review before contacting police.")
        if (handoff.payload["latitude"], handoff.payload["longitude"]) != (incident.latitude, incident.longitude):
            raise HTTPException(409, "The pin changed after preparation. Contact the control room with the updated location.")
        config = settings()
        try:
            async with httpx.AsyncClient(timeout=8, follow_redirects=False, trust_env=False) as client:
                result = await client.post(config.police_gateway_url, json=handoff.payload, headers={
                    "Authorization": f"Bearer {config.police_gateway_token}",
                    "Idempotency-Key": handoff.id,
                })
                result.raise_for_status()
                reference = result.json().get("acknowledgement_id")
                if isinstance(reference, str) and 2 <= len(reference.strip()) <= 160:
                    acknowledgement = reference.strip()
        except (httpx.HTTPError, ValueError, AttributeError):
            pass
        if not acknowledgement:
            handoff.status = "unconfirmed"
            record(db, "police.delivery_unconfirmed", incident, user, handoff_id=handoff.id)
    if acknowledgement:
        handoff.acknowledgement_id = acknowledgement
        handoff.acknowledged_at = now()
        handoff.status = "acknowledged"
        record(db, "police.handoff_acknowledged", incident, user, handoff_id=handoff.id)
    db.commit()
    return format_handoff(handoff)
