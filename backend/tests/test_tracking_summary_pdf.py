from hashlib import sha256
from uuid import uuid4

from reportlab import rl_config

from conftest import dispatch, report, verify


def test_private_pdf_renders_public_milestones_and_omits_internal_fields(client, staff, authenticated, monkeypatch):
    monkeypatch.setattr(rl_config, "pageCompression", 0)
    operator = authenticated("operator")
    responder = authenticated("responder")
    hospital = authenticated("hospital")
    incident_id, code = report(client, address="Synthetic entrance A & B", citizen_contact="Private caller fixture",
                               description="Private source narration fixture", latitude=13.63, longitude=79.41)
    verify(operator, incident_id)
    mission_id = dispatch(operator, incident_id, staff)
    tracking = f"/api/v1/public/track/{code}"
    path = tracking + "/report"
    before_departure = client.get(path)
    assert before_departure.status_code == 200, before_departure.text
    assert b"FIXTURE-001" not in before_departure.content

    for status in ("acknowledged", "en_route"):
        assert responder.post(f"/api/v1/missions/{mission_id}/progress", json={"status": status}).status_code == 200
    referral = operator.post(f"/api/v1/incidents/{incident_id}/referrals", json={"capacity_id": staff["capacity"]})
    assert referral.status_code == 201, referral.text
    confirmed = hospital.post(f"/api/v1/referrals/{referral.json()['id']}/decision", json={
        "accept": True, "reason": "Internal clinical reason fixture",
    })
    assert confirmed.status_code == 200, confirmed.text
    published = operator.post(f"/api/v1/incidents/{incident_id}/tracking-updates", json={
        "request_key": str(uuid4()), "message": "Published dispatch message fixture",
    })
    assert published.status_code == 201, published.text

    generated = client.get(path)
    assert generated.status_code == 200
    assert generated.headers["content-type"] == "application/pdf"
    assert generated.headers["cache-control"] == "no-store"
    assert "-summary.pdf" in generated.headers["content-disposition"]
    assert generated.content.startswith(b"%PDF-")
    for included in (b"Incident coordination summary", b"Synthetic entrance A & B", b"FIXTURE-001",
                     b"Referral accepted", b"Published dispatch message fixture", b"Crew travelling to the scene"):
        assert included in generated.content
    for excluded in (b"Private caller fixture", b"Private source narration fixture",
                     b"Internal clinical reason fixture", staff["operator"].encode(), code.encode()):
        assert excluded not in generated.content

    detailed = client.get(path + "?detail=reported")
    assert detailed.status_code == 200
    assert "-report.pdf" in detailed.headers["content-disposition"]
    for included in (b"Private source narration fixture", b"13.630000, 79.410000", b"Report received:"):
        assert included in detailed.content
    for excluded in (b"Private caller fixture", b"Internal clinical reason fixture", code.encode()):
        assert excluded not in detailed.content

    share = client.post(tracking + "/shares").json()
    assert client.get(f"/api/v1/public/track/{share['token']}/report?detail=reported").status_code == 404
    assert client.get(f"/api/v1/public/track/{share['token']}/report").status_code == 404

    checksum = sha256(generated.content).hexdigest()
    verify_path = path + "/verify"
    match = client.post(verify_path, json={"sha256": checksum})
    assert match.status_code == 200
    assert match.headers["cache-control"] == "no-store"
    assert match.json()["matches"] is True and match.json()["issued_at"]
    altered = sha256(generated.content + b"altered").hexdigest()
    assert client.post(verify_path, json={"sha256": altered}).json() == {"matches": False, "issued_at": None}
    _, other_code = report(client)
    assert client.post(f"/api/v1/public/track/{other_code}/report/verify", json={"sha256": checksum}).json()["matches"] is False
    assert client.post(f"/api/v1/public/track/{share['token']}/report/verify", json={"sha256": checksum}).status_code == 404
