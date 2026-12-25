from uuid import uuid4

from conftest import dispatch, report, verify


def test_native_responder_token_is_scoped_and_revocable(client, staff, authenticated):
    login = "/api/v1/auth/responder/login"
    credentials = {"email": "responder@example.com", "password": "test-passphrase-123"}
    denied = client.post(login, json={**credentials, "email": "admin@example.com"})
    assert denied.status_code == 403

    signed_in = client.post(login, json=credentials)
    assert signed_in.status_code == 200, signed_in.text
    assert signed_in.headers["cache-control"] == "no-store"
    assert "set-cookie" not in signed_in.headers
    access = signed_in.json()["access_token"]
    headers = {"Authorization": f"Bearer {access}"}
    assert client.get("/api/v1/auth/me", headers=headers).json()["role"] == "responder"
    assert client.get("/api/v1/responder/shift", headers=headers).status_code == 200
    operator = authenticated("operator")
    incident_id, _ = report(client)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    missions = client.get("/api/v1/missions", headers=headers)
    assert missions.status_code == 200
    assert any(mission["id"] == mission_id for mission in missions.json())
    update_id = str(uuid4())
    result = client.post(f"/api/v1/missions/{mission_id}/progress", headers=headers, json={
        "status": "acknowledged", "expected_status": "assigned", "client_update_id": update_id,
    })
    assert result.status_code == 200, result.text
    inbox = client.get("/api/v1/responder/notifications", headers=headers)
    assert inbox.status_code == 200
    assert inbox.json()["items"][0]["mission_id"] == mission_id
    assert result.json()["update_receipt"]["client_update_id"] == update_id
    support = client.post(f"/api/v1/missions/{mission_id}/support", headers=headers, json={
        "client_request_id": str(uuid4()), "kind": "delay", "details": "Synthetic delay report",
    })
    assert support.status_code == 201, support.text
    assert client.get("/api/v1/auth/sessions", headers=headers).status_code == 403

    browser_access = authenticated("responder").cookies["tera_access"]
    assert client.get("/api/v1/missions", headers={"Authorization": f"Bearer {browser_access}"}).status_code == 401
    assert client.get("/api/v1/missions", cookies={"tera_access": access}).status_code == 401

    assert client.post("/api/v1/auth/responder/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/missions", headers=headers).status_code == 401
