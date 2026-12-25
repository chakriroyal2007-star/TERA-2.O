from uuid import uuid4

from conftest import dispatch, report, verify


def test_only_explicit_dispatch_updates_appear_in_private_tracking(client, staff, authenticated):
    operator = authenticated("operator")
    outsider = authenticated("outsider")
    responder = authenticated("responder")
    incident_id, code = report(client)
    case = f"/api/v1/incidents/{incident_id}"
    tracking = f"/api/v1/public/track/{code}"
    message = "Synthetic update for the reporter."
    payload = {"request_key": str(uuid4()), "message": message}

    assert client.post(case + "/tracking-updates", json=payload).status_code == 401
    assert operator.post(case + "/tracking-updates", json=payload).status_code == 404
    verify(operator, incident_id)
    dispatch(operator, incident_id, staff)
    assert responder.post(case + "/tracking-updates", json=payload).status_code == 403
    assert outsider.post(case + "/tracking-updates", json=payload).status_code in (403, 404)

    first = operator.post(case + "/tracking-updates", json=payload)
    assert first.status_code == 201, first.text
    retry = operator.post(case + "/tracking-updates", json=payload)
    assert retry.json()["id"] == first.json()["id"]
    conflict = operator.post(case + "/tracking-updates", json={**payload, "message": "Another message"})
    assert conflict.status_code == 409

    private = client.get(tracking)
    updates = private.json()["tracking_updates"]
    assert len(updates) == 1
    assert updates[0]["message"] == message
    assert updates[0].keys() == {"id", "message", "created_at"}
    assert payload["request_key"] not in private.text
    assert responder.get(case).json()["tracking_updates"] == []
    detail = operator.get(case).json()
    assert len(detail["tracking_updates"]) == 1
    published = [entry for entry in detail["events"] if entry["kind"] == "tracking.update_published"]
    assert [entry["payload"] for entry in published] == [{"update_id": updates[0]["id"]}]

    share = client.post(tracking + "/shares").json()
    lookup = client.post("/api/v1/public/shared-tracking", json={"token": share["token"]})
    assert lookup.status_code == 200
    assert "tracking_updates" not in lookup.json()
    assert message not in lookup.text
