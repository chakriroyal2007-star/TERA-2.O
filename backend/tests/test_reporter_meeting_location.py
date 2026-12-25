from uuid import uuid4

from conftest import dispatch, report, verify


def test_meeting_location_is_private_and_does_not_change_the_incident_pin(client, staff, authenticated):
    operator = authenticated("operator")
    incident_id, code = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident_id)
    dispatch(operator, incident_id, staff)
    base = f"/api/v1/public/track/{code}"
    private_route = base + "/meeting-location"
    staff_route = f"/api/v1/incidents/{incident_id}"
    payload = {"request_key": str(uuid4()), "landmark": "Private meeting entrance",
               "latitude": 0, "longitude": 79.56}

    for _ in range(2):
        response = client.post(private_route, json=payload)
        assert response.status_code == 200, response.text
        assert response.json() == {"status": "received"}
    assert client.post(private_route, json={**payload, "latitude": 1}).status_code == 409
    assert client.post(private_route, json={**payload, "longitude": None}).status_code == 422
    assert client.post("/api/v1/public/track/TRK-invalid/meeting-location", json=payload).status_code == 404

    view = operator.get(staff_route)
    assert view.status_code == 200, view.text
    incident = view.json()
    assert (incident["latitude"], incident["longitude"]) == (13.63, 79.41)
    saved = incident["reporter_meeting_location"]
    assert (saved["landmark"], saved["latitude"], saved["longitude"]) == ("Private meeting entrance", 0, 79.56)
    events = [event for event in incident["events"] if event["kind"] == "reporter.meeting_location_received"]
    assert len(events) == 1
    assert events[0]["payload"] == {}

    public = client.get(base).json()
    assert public["incident_location"] == {"latitude": 13.63, "longitude": 79.41}
    assert "reporter_meeting_location" not in public
    responder_view = authenticated("responder").get(staff_route)
    assert responder_view.status_code == 200
    assert responder_view.json()["reporter_meeting_location"] is None
    assert authenticated("outsider").get(staff_route).status_code in (403, 404)


def test_intake_saves_meeting_point_once_with_incident(client, authenticated):
    from sqlalchemy import func, select
    from app.db import SessionLocal
    from app.models import ReporterMeetingLocation

    operator = authenticated("operator")
    payload = {
        "category": "road_collision",
        "reporting_for": "elsewhere",
        "description": "Synthetic accident report with a separate meeting point.",
        "address": "Synthetic incident location",
        "latitude": 13.63,
        "longitude": 79.41,
        "idempotency_key": str(uuid4()),
        "reporter_meeting_location": {"landmark": "Side entrance", "latitude": 0, "longitude": 79.56},
    }
    url = "/api/v1/incidents"
    assert client.post(url, json={**payload, "reporting_for": "invalid"}).status_code == 422
    rejected = client.post(url, json={
        **payload, "reporter_meeting_location": {"latitude": 0},
    })
    assert rejected.status_code == 422
    first = client.post(url, json=payload)
    assert first.status_code == 201, first.text
    incident_id = first.json()["id"]
    retry = client.post(url, json=payload)
    assert retry.json()["id"] == incident_id
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(ReporterMeetingLocation).where(
            ReporterMeetingLocation.incident_id == incident_id,
        )) == 1
    response = operator.get(f"/api/v1/incidents/{incident_id}").json()
    assert (response["latitude"], response["longitude"]) == (13.63, 79.41)
    assert response["reporting_for"] == "elsewhere"
    assert response["reporter_meeting_location"]["landmark"] == "Side entrance"
    assert response["reporter_meeting_location"]["latitude"] == 0
    public = client.get("/api/v1/public/track/" + first.json()["tracking_code"]).json()
    assert public["incident_location"] == {"latitude": 13.63, "longitude": 79.41}
    assert "reporter_meeting_location" not in public
