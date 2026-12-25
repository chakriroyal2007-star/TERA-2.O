import json
from datetime import timedelta

from app.db import SessionLocal
from app.models import Mission, now
from conftest import dispatch, report, verify


def test_public_tracking_distinguishes_live_stale_and_missing_gps(client, staff, authenticated):
    operator = authenticated("operator")
    responder = authenticated("responder")
    outsider = authenticated("outsider")
    incident_id, code = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    mission_path = f"/api/v1/missions/{mission_id}"
    path = f"/api/v1/public/track/{code}"
    alerts = "/api/v1/operations/acknowledgements"

    for status in ("acknowledged", "en_route"):
        assert responder.post(mission_path + "/progress", json={"status": status}).status_code == 200
    missing = client.get(path).json()
    assert missing["ambulance_location"] is None
    assert missing["eta_label"] == "ETA unavailable"
    assert missing["route_polyline"] == []
    assert operator.get(alerts).json() == []

    sample = responder.post(mission_path + "/telemetry", json={
        "latitude": 13.6, "longitude": 79.4, "accuracy": 12, "consent": True,
    })
    assert sample.status_code == 200, sample.text
    with SessionLocal() as db:
        mission = db.get(Mission, mission_id)
        mission.decision_routing_provider = "osrm"
        mission.decision_route_polyline = json.dumps([[13.6, 79.4], [13.63, 79.41]])
        mission.decision_eta_seconds = 180
        db.commit()
    fresh = client.get(path).json()
    assert fresh["ambulance_location"]["stale"] is False
    assert fresh["ambulance_location"]["accuracy_meters"] == 12
    assert fresh["eta_label"] == "3 min at dispatch"
    assert len(fresh["route_polyline"]) == 2

    with SessionLocal() as db:
        mission = db.get(Mission, mission_id)
        mission.location_at = now() - timedelta(seconds=90)
        db.commit()
    stale = client.get(path).json()
    assert stale["ambulance_location"]["stale"] is True
    assert stale["ambulance_location"]["latitude"] == 13.6
    assert stale["ambulance_location"]["age_seconds"] >= 90
    assert stale["eta_seconds"] is None
    assert stale["distance_meters"] is None
    assert stale["route_polyline"] == []
    assert operator.get(f"/api/v1/incidents/{incident_id}").json()["mission"]["gps_status"] == "stale"
    entries = operator.get(alerts).json()
    assert len(entries) == 1
    assert entries[0]["kind"] == "gps_delayed"
    assert entries[0]["mission_id"] == mission_id
    assert entries[0]["recipient"] == "FIXTURE-001"
    assert outsider.get(alerts).json() == []
    assert responder.get(alerts).status_code == 403

    resumed = responder.post(mission_path + "/telemetry", json={
        "latitude": 13.61, "longitude": 79.41, "consent": True,
    })
    assert resumed.status_code == 200
    assert operator.get(alerts).json() == []
    assert client.get(path).json()["ambulance_location"]["stale"] is False

    with SessionLocal() as db:
        mission = db.get(Mission, mission_id)
        mission.location_at = now() - timedelta(seconds=90)
        mission.telemetry_consent = False
        db.commit()
    assert client.get(path).json()["ambulance_location"] is None
    assert operator.get(alerts).json() == []


def test_recent_road_estimate_refreshes_from_telemetry_and_is_throttled(client, staff, authenticated, monkeypatch):
    from app.config import settings
    from app.models import Incident
    from app.routing.schemas import RouteResult
    from app.routing.service import RoutingService
    from app.security import redis

    operator = authenticated("operator")
    responder = authenticated("responder")
    incident_id, code = report(client, latitude=13.65, longitude=79.45)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    prefix = f"/api/v1/missions/{mission_id}"
    for status in ("acknowledged", "en_route"):
        assert responder.post(prefix + "/progress", json={"status": status}).status_code == 200

    routes = []

    async def directions(self, origin, destination):
        routes.append((origin, destination))
        return RouteResult(
            origin=list(origin), destination=list(destination), provider="osrm",
            duration_seconds=240, distance_meters=5000,
            polyline=[list(origin), list(destination)], summary="Road test fixture",
        )

    monkeypatch.setattr(settings(), "routing_provider", "osrm")
    monkeypatch.setattr(RoutingService, "get_directions", directions)
    gps = {"latitude": 13.61, "longitude": 79.41, "accuracy": 10, "consent": True}
    for latitude in (13.61, 13.62):
        assert responder.post(prefix + "/telemetry", json={**gps, "latitude": latitude}).status_code == 200
    assert routes == [((13.61, 79.41), (13.65, 79.45))]

    path = f"/api/v1/public/track/{code}"
    current = client.get(path).json()
    assert current["eta_source"] == "live_road"
    assert current["eta_label"] == "4 min from recent GPS"
    assert current["distance_meters"] == 5000
    assert current["route_polyline"] == [[13.61, 79.41], [13.65, 79.45]]

    with SessionLocal() as db:
        db.get(Incident, incident_id).latitude = 13.66
        db.commit()
    assert client.get(path).json()["eta_source"] != "live_road"

    async def unavailable(self, origin, destination):
        return RouteResult(
            origin=list(origin), destination=list(destination), provider="straight_line",
            status="unavailable", straight_line=True, distance_meters=4000, summary="Distance only",
        )

    monkeypatch.setattr(RoutingService, "get_directions", unavailable)
    redis.delete(f"mission:live-road-route:{mission_id}:refresh")
    assert responder.post(prefix + "/telemetry", json=gps).status_code == 200
    assert client.get(path).json()["eta_source"] is None
