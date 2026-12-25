from fastapi.testclient import TestClient

from app.main import app


def test_emergency_profile_requires_consent_and_stays_private(client, authenticated):
    path = "/api/v1/auth/emergency-profile"
    citizen = authenticated("citizen")
    operator = authenticated("operator")
    assert client.get(path).status_code == 401
    assert operator.get(path).status_code == 403
    assert citizen.get(path).json() == {"contacts": [], "health": None}
    contact = {"name": "Synthetic contact", "phone": "+911234567890"}
    with TestClient(app, cookies=citizen.cookies) as no_csrf:
        assert no_csrf.post(path + "/contacts", json={"contacts": [contact]}).status_code == 403
    saved = citizen.post(path + "/contacts", json={"contacts": [contact]})
    assert saved.status_code == 200
    assert saved.headers["cache-control"] == "no-store"
    assert citizen.post(path + "/health", json={"allergies": "Synthetic allergy"}).status_code == 422
    assert citizen.post(path + "/health", json={"consent_to_store": True, "source": "clinically_verified"}).status_code == 422
    health = citizen.post(path + "/health", json={"allergies": "Synthetic allergy", "consent_to_store": True})
    assert health.json()["health"]["source"] == "self_reported"
    assert health.json()["health"]["consented_at"]
    profile = citizen.get(path).json()
    assert profile["contacts"][0]["name"] == contact["name"]
    assert profile["health"]["allergies"] == "Synthetic allergy"
    assert "health" not in citizen.get("/api/v1/auth/me").json()
    assert citizen.delete(path + "/health").json() == {"health": None}
    assert citizen.get(path).json()["contacts"][0]["name"] == contact["name"]
    assert citizen.post(path + "/contacts", json={"contacts": []}).json() == {"contacts": []}
    assert citizen.get(path).json() == {"contacts": [], "health": None}


def test_contact_sharing_is_case_specific_explicit_and_revocable(client, staff, authenticated):
    from conftest import dispatch, report, verify

    citizen = authenticated("citizen")
    operator = authenticated("operator")
    outsider = authenticated("outsider")
    responder = authenticated("responder")
    incident_id, code = report(client)
    verify(operator, incident_id)
    dispatch(operator, incident_id, staff)
    tracking = f"/api/v1/public/track/{code}"
    case_id = client.get(tracking).json()["case_id"]
    path = f"/api/v1/account/tracking/{case_id}/emergency-contacts"
    detail = f"/api/v1/incidents/{incident_id}"
    selected = {"name": "Selected synthetic contact", "phone": "+911234567890"}
    unselected = {"name": "Unselected synthetic contact", "phone": "+911234567891"}
    payload = {"contacts": [[selected["name"], selected["phone"]]], "consent_to_share": True}

    assert citizen.get(path).status_code == 404
    assert citizen.post(tracking + "/save-to-account").status_code == 200
    assert citizen.post("/api/v1/auth/emergency-profile/contacts", json={"contacts": [selected, unselected]}).status_code == 200
    assert citizen.get(path).json()["shared"] is None
    assert citizen.put(path, json={**payload, "consent_to_share": False}).status_code == 422
    assert citizen.put(path, json={**payload, "contacts": [["Unknown contact", "+911234567892"]]}).status_code == 409
    assert citizen.put(path, json=payload).status_code == 200
    assert operator.get(detail).json()["shared_emergency_contacts"]["contacts"][0]["name"] == selected["name"]
    assert unselected["name"] not in operator.get(detail).text
    assert selected["name"] not in client.get(tracking).text
    assert selected["name"] not in responder.get(detail).text
    assert outsider.get(detail).status_code in (403, 404)
    assert operator.get(path).status_code == 403
    assert citizen.delete(path).json() == {"shared": None}
    assert operator.get(detail).json()["shared_emergency_contacts"] is None
    assert len(citizen.get(path).json()["available"]) == 2
