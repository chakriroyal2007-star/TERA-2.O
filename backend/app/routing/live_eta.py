"""Refresh the citizen-facing road estimate after a recent mission GPS fix."""

import asyncio
import json
import logging
from datetime import datetime

from app.config import settings
from app.db import SessionLocal
from app.models import Incident, Mission
from app.security import redis
from app.telemetry import STALE_TELEMETRY_THRESHOLD_SECONDS, location_age_seconds
from .service import RoutingService

logger = logging.getLogger(__name__)

ROAD_PROVIDERS = ("osrm", "google", "mapbox")
REFRESH_INTERVAL_SECONDS = 15


def _route_key(mission_id: str) -> str:
    return f"mission:live-road-route:{mission_id}"


async def refresh_live_route(mission_id: str):
    if settings().routing_provider.lower() not in ROAD_PROVIDERS:
        return
    try:
        if not redis.set(f"{_route_key(mission_id)}:refresh", "1", ex=REFRESH_INTERVAL_SECONDS, nx=True):
            return
        with SessionLocal() as db:
            mission = db.get(Mission, mission_id)
            if not mission or mission.status != "en_route" or not mission.telemetry_consent:
                return
            recorded_at = mission.location_at
            age = location_age_seconds(recorded_at)
            if recorded_at is None or age is None or age > STALE_TELEMETRY_THRESHOLD_SECONDS:
                return
            incident = db.get(Incident, mission.incident_id)
            if not incident or (incident.case_id or "").startswith("DEMO-"):
                return
            origin = (mission.latitude, mission.longitude)
            destination = (incident.latitude, incident.longitude)
            if None in origin or None in destination:
                return

        route = await asyncio.wait_for(RoutingService().get_directions(origin, destination), timeout=5)
        if (route.status != "available" or route.straight_line or route.provider not in ROAD_PROVIDERS
                or route.duration_seconds is None):
            redis.delete(_route_key(mission_id))
            return
        redis.setex(_route_key(mission_id), STALE_TELEMETRY_THRESHOLD_SECONDS, json.dumps({
            "recorded_at": recorded_at.isoformat(),
            "destination": destination,
            "duration_seconds": round(route.duration_seconds),
            "distance_meters": route.distance_meters,
            "polyline": route.polyline,
        }))
    except Exception:
        logger.warning("Could not refresh mission road route", exc_info=True)


def recent_live_route(mission_id: str, latitude: float | None, longitude: float | None):
    try:
        raw = redis.get(_route_key(mission_id))
        if not raw:
            return None
        snapshot = json.loads(raw)
        age = location_age_seconds(datetime.fromisoformat(snapshot["recorded_at"]))
        if age is not None and age <= STALE_TELEMETRY_THRESHOLD_SECONDS and snapshot["destination"] == [latitude, longitude]:
            return snapshot
    except Exception:
        logger.debug("Could not read cached mission road route", exc_info=True)
    return None
