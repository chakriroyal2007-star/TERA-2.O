from datetime import timedelta

from sqlalchemy import select

from app.db import SessionLocal
from app.models import TrackingShare, now
from conftest import report


def test_share_exposes_only_limited_status_and_can_be_revoked(client):
    _, code = report(client, latitude=13.63, longitude=79.41)
    _, other_code = report(client)
    path = f"/api/v1/public/track/{code}/shares"
    create = client.post(path)
    assert create.status_code == 201, create.text
    assert create.headers["cache-control"] == "no-store"
    share = create.json()
    lookup = "/api/v1/public/shared-tracking"
    result = client.post(lookup, json={"token": share["token"]})
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    assert result.json().keys() == {"case_id", "status"}
    assert result.json()["status"] == "reported"

    shares = client.get(path).json()
    assert shares == [{k: v for k, v in share.items() if k != "token"}]
    assert client.post(lookup, json={"token": code}).status_code == 422
    assert client.get(f"/api/v1/public/track/{share['token']}").status_code == 404
    assert client.delete(f"/api/v1/public/track/{other_code}/shares/{share['id']}").status_code == 404
    assert client.delete(path + "/" + share["id"]).status_code == 200
    assert client.delete(path + "/" + share["id"]).status_code == 200
    assert client.post(lookup, json={"token": share["token"]}).status_code == 404
    assert client.get(path).json() == []


def test_share_expiry_and_active_limit(client):
    _, code = report(client)
    path = f"/api/v1/public/track/{code}/shares"
    first = client.post(path).json()
    for _ in range(4):
        assert client.post(path).status_code == 201
    assert client.post(path).status_code == 409
    with SessionLocal() as db:
        share = db.scalar(select(TrackingShare).where(TrackingShare.id == first["id"]))
        assert share.token_hash != first["token"]
        share.expires_at = now() - timedelta(seconds=1)
        db.commit()
    assert client.post("/api/v1/public/shared-tracking", json={"token": first["token"]}).status_code == 404
    assert len(client.get(path).json()) == 4
    assert client.post(path).status_code == 201
