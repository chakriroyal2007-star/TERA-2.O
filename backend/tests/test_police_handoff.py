import httpx
from app import police_handoff
from app.config import PoliceStation, settings
from conftest import report, verify


def test_handoff_routes_only_verified_case_to_nearest_eligible_station(client, staff, authenticated, monkeypatch):
    config = settings()
    stations = [
        PoliceStation(id=id, organization_id=organization, name=id, phone="+919000000100",
                      latitude=latitude, longitude=79.41, coverage_km=10)
        for id, organization, latitude in (
            ("wrong-organization", "other", 13.63),
            ("farther", staff["organization"], 13.67),
            ("nearest", staff["organization"], 13.632),
        )
    ]
    monkeypatch.setattr(config, "police_stations", stations)
    monkeypatch.setattr(config, "police_gateway_url", "https://police-gateway.invalid/notifications")
    monkeypatch.setattr(config, "police_gateway_token", "fixture-token")
    attempts = []

    class Partner:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, *, json, headers):
            attempts.append((url, json, headers))
            status = 202 if len(attempts) == 1 else 200
            return httpx.Response(status, request=httpx.Request("POST", url), json={
                "acknowledgement_id": "CONTROL-123" if status == 200 else None,
            })

    monkeypatch.setattr(police_handoff.httpx, "AsyncClient", Partner)
    operator = authenticated("operator")
    outsider = authenticated("outsider")
    incident, code = report(client, latitude=13.63, longitude=79.41,
                            citizen_contact="Private phone fixture", description="Original raw report fixture")
    path = f"/api/v1/incidents/{incident}/police-handoff"
    data = {"station_id": "nearest", "summary": "Verified obstruction at the incident entrance."}
    assert client.post(path, json=data).status_code == 401
    assert operator.post(path, json=data).status_code == 409
    assert attempts == []
    verify(operator, incident)
    assert outsider.get(path).status_code == 404
    assert operator.get(path).json()["station"]["id"] == "nearest"
    assert operator.post(path, json={**data, "station_id": "wrong-organization"}).status_code == 409

    original = operator.post(path, json=data)
    assert original.status_code == 200, original.text
    assert original.json()["status"] == "unconfirmed"
    assert operator.get("/api/v1/operations/acknowledgements").json()[0]["kind"] == "police"
    replay = operator.post(path, json={})
    assert replay.json()["acknowledgement_id"] == "CONTROL-123"
    assert operator.get("/api/v1/operations/acknowledgements").json() == []
    assert attempts[0] == attempts[1]
    url, payload, headers = attempts[0]
    assert url == config.police_gateway_url
    assert headers["Authorization"] == "Bearer fixture-token"
    assert (payload["latitude"], payload["longitude"]) == (13.63, 79.41)
    assert payload["station"]["id"] == "nearest"
    for value in (code, "Private phone fixture", "Original raw report fixture"):
        assert value not in str(payload)
    assert operator.post(path, json={}).json()["status"] == "acknowledged"
    assert len(attempts) == 2


def test_operator_can_prepare_and_record_phone_acknowledgement_without_gateway(client, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "police_stations", [])
    monkeypatch.setattr(settings(), "police_gateway_url", "")
    operator = authenticated("operator")
    incident, _ = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident)
    path = f"/api/v1/incidents/{incident}/police-handoff"
    assert operator.get(path).json()["station"] is None
    prepared = operator.post(path, json={"summary": "Verified event requires traffic coordination."})
    assert prepared.json()["status"] == "prepared"
    assert operator.post(path, json={"acknowledgement_id": "Control room 42"}).json()["status"] == "acknowledged"


def test_operator_can_select_an_eligible_station_by_jurisdiction(client, staff, authenticated, monkeypatch):
    monkeypatch.setattr(settings(), "police_gateway_url", "")
    monkeypatch.setattr(settings(), "police_stations", [
        PoliceStation(id=station, name=station, organization_id=staff["organization"], phone="+919000000100",
                      latitude=latitude, longitude=79.41, coverage_km=10)
        for station, latitude in (("near", 13.63), ("jurisdiction", 13.65), ("outside", 14.0))
    ])
    operator = authenticated("operator")
    incident, _ = report(client, latitude=13.63, longitude=79.41)
    verify(operator, incident)
    path = f"/api/v1/incidents/{incident}/police-handoff"
    assert [station["id"] for station in operator.get(path).json()["candidates"]] == ["near", "jurisdiction"]
    payload = {"summary": "Verified event requires traffic coordination."}
    assert operator.post(path, json={**payload, "station_id": "outside"}).status_code == 409
    result = operator.post(path, json={**payload, "station_id": "jurisdiction"})
    assert result.status_code == 200, result.text
    assert result.json()["payload"]["station"]["id"] == "jurisdiction"
