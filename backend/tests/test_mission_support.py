from uuid import uuid4

from conftest import dispatch, report, verify


def test_responder_support_is_private_idempotent_and_reviewed(client, staff, authenticated):
    operator, responder = authenticated("operator"), authenticated("responder")
    outsider = authenticated("outsider")
    incident_id, tracking_code = report(client)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    path = f"/api/v1/missions/{mission_id}/support"
    queue = "/api/v1/dispatch/mission-support"
    data = {"client_request_id": str(uuid4()), "kind": "breakdown", "details": "Private fixture detail"}

    assert operator.post(path, json=data).status_code == 403
    assert outsider.get(path).status_code == 404
    added = responder.post(path, json=data)
    assert added.status_code == 201, added.text
    item = added.json()
    assert item["status"] == "pending"
    assert responder.post(path, json=data).json()["id"] == item["id"]
    assert responder.post(path, json={**data, "client_request_id": str(uuid4())}).status_code == 409
    assert responder.post(path, json={**data, "details": "Different content"}).status_code == 409
    assert outsider.get(queue).json() == []
    assert [entry["id"] for entry in operator.get(queue).json()] == [item["id"]]

    review = f"{path}/{item['id']}/review"
    assert responder.post(review, json={"status": "acknowledged"}).status_code == 403
    assert operator.post(review, json={"status": "resolved", "resolution": "Fixture action"}).status_code == 409
    assert operator.post(review, json={"status": "acknowledged"}).json()["status"] == "acknowledged"
    assert operator.post(review, json={"status": "resolved", "resolution": "Fixture team notified"}).json()["status"] == "resolved"
    assert operator.get(queue).json() == []
    assert responder.get(path).json()[0]["resolution"] == "Fixture team notified"
    assert "Private fixture detail" not in client.get(f"/api/v1/public/track/{tracking_code}").text
    missions = responder.get("/api/v1/missions").json()
    assert next(mission["status"] for mission in missions if mission["id"] == mission_id) == "assigned"
