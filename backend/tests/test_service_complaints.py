from uuid import uuid4

from conftest import report
from app.db import SessionLocal
from app.models import User
from app.security import passwords


def test_complaint_retry_privacy_and_admin_resolution(client, authenticated, staff):
    citizen = authenticated("citizen")
    with SessionLocal.begin() as db:
        db.add(User(
            email="second-citizen@example.com", name="Other citizen",
            password_hash=passwords.hash("test-passphrase-123"), role="citizen", verified=True,
        ))
    other = authenticated("second-citizen")
    operator = authenticated("operator")
    admin = authenticated("admin")
    _, code = report(client)
    assert citizen.post(f"/api/v1/public/track/{code}/save-to-account").status_code == 200
    case_id = citizen.get("/api/v1/account/tracking").json()[0]["case_id"]
    personal = "/api/v1/account/complaints"
    queue = "/api/v1/admin/complaints"
    body = {
        "request_id": str(uuid4()), "category": "reporting", "case_id": case_id,
        "description": "The map instructions were difficult to find.",
    }
    assert other.post(personal, json=body).status_code == 404
    saved = citizen.post(personal, json=body)
    assert saved.status_code == 201, saved.text
    complaint = saved.json()
    assert complaint["status"] == "submitted"
    retry = citizen.post(personal, json=body)
    assert retry.status_code == 200 and retry.json()["id"] == complaint["id"]
    assert citizen.post(personal, json={**body, "category": "other"}).status_code == 409
    assert other.get(personal).json()["items"] == []
    assert operator.get(queue).status_code == 403
    assert citizen.get(queue).status_code == 403
    assert admin.get(queue + "?status=submitted").json()["items"][0]["case_id"] == case_id
    review = queue + "/" + complaint["id"] + "/review"
    start = {"expected_status": "submitted", "status": "in_review"}
    assert admin.post(review, json=start).status_code == 200
    assert admin.post(review, json=start).status_code == 409
    reply = "We updated the instructions for selecting a location."
    assert admin.post(review, json={
        "expected_status": "in_review", "status": "resolved", "reply": reply,
    }).status_code == 200
    result = citizen.get(personal)
    assert result.headers["cache-control"] == "no-store"
    assert result.json()["items"][0]["reply"] == reply
    assert other.get(personal).json()["items"] == []
