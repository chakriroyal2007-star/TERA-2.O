from app.config import settings
import pytest


def test_security_headers_present(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert "default-src 'self'" in res.headers["Content-Security-Policy"]
    assert "geolocation=(self)" in res.headers["Permissions-Policy"]


def test_state_changes_use_the_explicit_origin_allowlist(client):
    payload = {"category": "medical", "description": "Synthetic test report", "address": "Fixture entrance"}
    res = client.post("/api/v1/incidents", json=payload, headers={"Origin": settings().public_url})
    assert res.status_code == 201
    res = client.post("/api/v1/incidents", json=payload, headers={"Origin": "https://unconfigured-fixture.vercel.app"})
    assert res.status_code == 403


def test_request_size_limit_rejects_oversized_payload(client):
    res = client.post(
        "/api/v1/public/incidents",
        headers={"Content-Length": str(15 * 1024 * 1024)},
        content=b"x" * 10,
    )
    assert res.status_code == 413
    assert "exceeds maximum allowed size" in res.json()["detail"]


@pytest.mark.parametrize(("image_format", "mime"), [
    ("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp"),
    ("GIF", "image/jpeg"),
])
def test_evidence_only_decodes_supported_image_formats(client, image_format, mime):
    from io import BytesIO
    from PIL import Image

    photo = BytesIO()
    Image.new("RGB", (8, 8), "green").save(photo, format=image_format)
    res = client.post("/api/v1/public/evidence", files={"file": ("fixture", photo.getvalue(), mime)})
    assert res.status_code == (422 if image_format == "GIF" else 201)


def test_captcha_pow_verification(client, monkeypatch):
    monkeypatch.setattr(settings(), "captcha_provider", "pow")
    monkeypatch.setattr(settings(), "testing", False)

    # Missing token -> 400
    payload = {
        "category": "medical",
        "description": "Critical emergency requiring immediate ambulance assistance",
        "address": "MG Road Metro Station",
    }
    res = client.post("/api/v1/public/incidents", json=payload)
    assert res.status_code == 400
    assert "Bot verification challenge token is required" in res.json()["detail"]

    # Invalid PoW token -> 400
    payload["captcha_token"] = "challenge:invalidnonce"
    res = client.post("/api/v1/public/incidents", json=payload)
    assert res.status_code == 400

    # Valid PoW token (hash starts with 0000)
    import hashlib
    challenge = "testchallenge123"
    nonce = 0
    while True:
        d = hashlib.sha256(f"{challenge}:{nonce}".encode()).hexdigest()
        if d.startswith("0000"):
            break
        nonce += 1

    payload["captcha_token"] = f"{challenge}:{nonce}"
    res = client.post("/api/v1/public/incidents", json=payload)
    assert res.status_code == 201
    assert "case_id" in res.json()
