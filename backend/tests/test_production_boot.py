import pytest
from app.config import settings


def test_production_refuses_placeholder_secret_key(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("TESTING", "false")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("PUBLIC_URL", "https://tera.example.com")
    monkeypatch.setenv("SECRET_KEY", "local-development-change-this-to-a-random-64-character-secret")
    settings.cache_clear()
    with pytest.raises(RuntimeError, match="placeholder SECRET_KEY"):
        settings()


def test_production_refuses_placeholder_s3_secret(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("TESTING", "false")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("PUBLIC_URL", "https://tera.example.com")
    monkeypatch.setenv("SECRET_KEY", "valid-high-entropy-production-secret-key-64-chars-long-1234567890")
    monkeypatch.setenv("S3_ENDPOINT", "https://private-storage.invalid")
    monkeypatch.setenv("S3_SECRET_KEY", "tera-local-storage-secret")
    settings.cache_clear()
    with pytest.raises(RuntimeError, match="placeholder S3_SECRET_KEY"):
        settings()


def test_production_refuses_placeholder_db_password(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("TESTING", "false")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("PUBLIC_URL", "https://tera.example.com")
    monkeypatch.setenv("SECRET_KEY", "valid-high-entropy-production-secret-key-64-chars-long-1234567890")
    monkeypatch.setenv("S3_SECRET_KEY", "valid-high-entropy-s3-production-secret-key-1234567890")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:tera-local-database-password@postgres:5432/tera")
    settings.cache_clear()
    with pytest.raises(RuntimeError, match="placeholder DATABASE_URL"):
        settings()


def test_vercel_production_uses_secure_cookies_and_allows_unused_s3_defaults(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql://fixture:temporary@postgres-host.invalid/tera")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("TESTING", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("PUBLIC_URL", "https://tera-2-0.vercel.app")
    monkeypatch.setenv("SECRET_KEY", "isolated-hosted-deployment-secret-for-test-only")
    monkeypatch.setenv("S3_ENDPOINT", "")
    monkeypatch.setenv("S3_SECRET_KEY", "tera-local-storage-secret")
    settings.cache_clear()
    try:
        assert settings().environment == "production"
        assert settings().cookie_secure is True
    finally:
        settings.cache_clear()


def test_production_refuses_insecure_transport(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("TESTING", "false")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    monkeypatch.setenv("PUBLIC_URL", "http://tera.example.com")
    monkeypatch.setenv("SECRET_KEY", "valid-high-entropy-production-secret-key-64-chars-long-1234567890")
    settings.cache_clear()
    with pytest.raises(RuntimeError, match="Production requires HTTPS and secure cookies"):
        settings()


def test_production_refuses_dev_mode_flag(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("TESTING", "false")
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("PUBLIC_URL", "https://tera.example.com")
    monkeypatch.setenv("SECRET_KEY", "valid-high-entropy-production-secret-key-64-chars-long-1234567890")
    monkeypatch.setenv("DEV_MODE", "true")
    settings.cache_clear()
    with pytest.raises(RuntimeError, match="DEV_MODE=true"):
        settings()


def test_dev_mode_allowed_in_development(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEV_MODE", "true")
    monkeypatch.setenv("SECRET_KEY", "isolated-dev-secret-key-minimum-32-chars")
    settings.cache_clear()
    s = settings()
    assert s.dev_mode is True
    settings.cache_clear()


def test_correlation_id_middleware(client):
    # Generates ID if not provided
    res1 = client.get("/api/v1/health")
    assert res1.status_code == 200
    assert "X-Correlation-ID" in res1.headers
    corr1 = res1.headers["X-Correlation-ID"]
    assert len(corr1) >= 16

    # Preserves incoming ID
    custom_id = "test-custom-trace-uuid-12345"
    res2 = client.get("/api/v1/health", headers={"X-Correlation-ID": custom_id})
    assert res2.status_code == 200
    assert res2.headers["X-Correlation-ID"] == custom_id


def test_access_logs_exclude_private_tracking_codes(client, caplog):
    import json

    with caplog.at_level("INFO", logger="tera.access"):
        response = client.get("/api/v1/public/track/TRK-private-test-code")
    assert response.status_code == 404
    entries = [json.loads(entry.message) for entry in caplog.records if entry.name == "tera.access"]
    assert entries[-1]["path"].endswith("/public/track/{code}")
    assert "TRK-private-test-code" not in caplog.text


def test_readiness_probe(client):
    res = client.get("/ready")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] in ("ready", "degraded")
    assert "database" in data["checks"]
    assert data["checks"]["database"] == "up"

    res_api = client.get("/api/v1/ready")
    assert res_api.status_code == 200


def test_readiness_requires_the_deployed_schema(client, monkeypatch):
    from app import main

    monkeypatch.setattr(main, "deployed_migration_heads", lambda: {"new-revision"})
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "migration-required"


def test_serverless_without_persistent_storage_closes_new_emergency_intake(client, monkeypatch, tmp_path):
    from io import BytesIO
    from PIL import Image

    config = settings()
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setattr(config, "recordings_dir", str(tmp_path))
    monkeypatch.setattr(config, "environment", "production")
    monkeypatch.setattr(config, "s3_endpoint", "")
    monkeypatch.setattr(config, "testing", False)
    monkeypatch.setattr(config, "public_emergency_intake_enabled", True)
    monkeypatch.setattr(config, "pilot_dispatch_enforced", True)

    readiness = client.get("/api/v1/ready")
    assert readiness.status_code == 503
    assert readiness.json()["checks"]["storage"] == "persistent-storage-required"
    assert client.get("/api/v1/public/intake-status").json() == {"state": "unavailable"}
    assert client.get("/api/v1/speech/health").json()["audio_processing_ready"] is False

    audio = client.post("/api/v1/voice/transcribe", files={"file": ("fixture.wav", b"0" * 200, "audio/wav")})
    assert audio.status_code == 503
    image = BytesIO()
    Image.new("RGB", (4, 4)).save(image, format="JPEG")
    evidence = client.post("/api/v1/public/evidence", files={"file": ("fixture.jpg", image.getvalue(), "image/jpeg")})
    assert evidence.status_code == 503
    assert not list(tmp_path.iterdir())

    report = client.post("/api/v1/incidents", json={
        "category": "medical", "description": "Synthetic manual emergency report", "address": "Synthetic entrance",
    })
    assert report.status_code == 503


def test_prometheus_metrics(client):
    res = client.get("/metrics")
    assert res.status_code == 200
    assert "text/plain" in res.headers["content-type"]
    text = res.text
    assert "tera_incidents_total" in text
    assert "tera_active_missions" in text
    assert "tera_fleet_total" in text
    assert "tera_service_health 1" in text

    res_v1 = client.get("/api/v1/metrics")
    assert res_v1.status_code == 200



def test_production_refuses_testing_flag(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("TESTING", "true")
    settings.cache_clear()
    with pytest.raises(RuntimeError, match="TESTING=true"):
        settings()
    settings.cache_clear()


def test_worker_status_observes_success_error_and_expired_heartbeat(authenticated, monkeypatch):
    from app import worker_status
    from app.config import settings
    from app.security import redis

    monkeypatch.setattr(settings(), "responder_email_notifications", True)
    monkeypatch.setattr(settings(), "demo_mode", False)
    admin = authenticated("admin")
    operator = authenticated("operator")
    path = "/api/v1/system"
    assert operator.get(path).status_code == 403
    assert admin.get(path).json()["workers"]["reservation"]["status"] == "not_reporting"

    heartbeat = worker_status.WorkerHeartbeat("reservation")
    heartbeat.publish("running")
    state = admin.get(path).json()["workers"]["reservation"]
    assert state["status"] == "running"
    assert state["observed_at"]
    assert 0 < redis.ttl(heartbeat.key) <= worker_status.HEARTBEAT_TTL_SECONDS

    heartbeat.publish("error")
    assert admin.get(path).json()["workers"]["reservation"]["status"] == "error"
    heartbeat.publish("running")
    assert admin.get(path).json()["workers"]["reservation"]["status"] == "running"

    redis.delete(heartbeat.key)
    assert admin.get(path).json()["workers"]["reservation"]["status"] == "not_reporting"

    def unavailable(_key):
        raise ConnectionError("Simulated Redis failure")

    monkeypatch.setattr(redis, "get", unavailable)
    assert admin.get(path).json()["workers"]["reservation"]["status"] == "monitor_unavailable"
    monkeypatch.setattr(settings(), "responder_email_notifications", False)
    assert admin.get(path).json()["workers"]["responder_email"]["status"] == "disabled"


def test_readiness_reports_required_dependencies_without_leaking_errors(client, monkeypatch, tmp_path):
    from app import main

    def unavailable(*_args, **_kwargs):
        raise RuntimeError("synthetic connection details that should stay private")

    monkeypatch.setattr(settings(), "recordings_dir", str(tmp_path))
    monkeypatch.setattr(settings(), "s3_endpoint", "")
    assert client.get("/api/v1/ready").json()["checks"] == {
        "database": "up", "redis": "up", "storage": "up", "object_storage": "disabled",
    }
    assert not list(tmp_path.iterdir())

    with monkeypatch.context() as patch:
        patch.setattr(main.redis, "ping", unavailable)
        readiness = client.get("/api/v1/ready")
        assert readiness.status_code == 503
        assert readiness.json()["checks"]["redis"] == "in-memory-fallback"
        assert client.get("/api/v1/health").status_code == 200

    with monkeypatch.context() as patch:
        patch.setattr(main.engine, "connect", unavailable)
        patch.setattr(main, "TemporaryFile", unavailable)
        readiness = client.get("/api/v1/ready")
        assert readiness.status_code == 503
        assert readiness.json()["checks"]["database"] == "down"
        assert readiness.json()["checks"]["storage"] == "down"
        assert "synthetic connection details" not in readiness.text
        metrics = client.get("/api/v1/metrics")
        assert metrics.status_code == 503
        assert "tera_service_health 0" in metrics.text
        assert "tera_incidents_total" not in metrics.text


def test_readiness_checks_configured_private_bucket(client, monkeypatch):
    from app import main

    class Storage:
        def head_bucket(self, *, Bucket):
            assert Bucket == "isolated-tera-bucket"

    monkeypatch.setattr(settings(), "s3_endpoint", "http://bucket.invalid")
    monkeypatch.setattr(settings(), "s3_bucket", "isolated-tera-bucket")
    monkeypatch.setattr(main, "get_s3", Storage)
    response = client.get("/api/v1/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["object_storage"] == "up"

    monkeypatch.setattr(main, "get_s3", lambda: None)
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["object_storage"] == "down"


def test_private_storage_passes_regional_session_credentials(monkeypatch):
    from app.speech import storage

    config = settings()
    monkeypatch.setattr(config, "s3_endpoint", "https://bucket.invalid/storage/v1/s3")
    monkeypatch.setattr(config, "s3_region", "ap-south-1")
    monkeypatch.setattr(config, "s3_session_token", "test-session-token")
    marker = object()

    def make_client(service, **kwargs):
        assert service == "s3"
        assert kwargs["aws_session_token"] == "test-session-token"
        assert kwargs["region_name"] == "ap-south-1"
        assert kwargs["config"].s3 == {"addressing_style": "path"}
        return marker

    monkeypatch.setattr(storage.boto3, "client", make_client)
    assert storage.get_s3() is marker


def test_hosted_workflow_demo_cannot_use_the_live_project(monkeypatch):
    from app.config import ConfigurationError

    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("VERCEL_ENV", "production")
    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "tera-2-0.vercel.app")
    monkeypatch.setenv("VERCEL_URL", "tera-2-release.vercel.app")
    monkeypatch.setenv("HOSTED_WORKFLOW_DEMO", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql://postgres.demo:secret@aws-1-ap-south-1.pooler.supabase.com/postgres")
    with pytest.raises(ConfigurationError, match="own protected project"):
        settings.__wrapped__()


def test_backup_health_reports_current_overdue_and_failed_states(tmp_path, monkeypatch, authenticated):
    from datetime import timedelta
    from app.models import now

    config = settings()
    monkeypatch.setattr(config, "backup_status_dir", str(tmp_path))
    monkeypatch.setattr(config, "backup_max_age_hours", 24)
    admin = authenticated("admin")

    def health():
        return admin.get("/api/v1/system").json()["backup"]

    success = tmp_path / "latest-success"
    attempt = tmp_path / "latest-attempt"
    assert health()["status"] == "no_verified_backup"
    previous = int((now() - timedelta(hours=25)).timestamp())
    success.write_text(f"succeeded {previous}\n")
    assert health()["status"] == "overdue"
    recent = int((now() - timedelta(seconds=2)).timestamp())
    success.write_text(f"succeeded {recent}\n")
    attempt.write_text(f"succeeded {recent}\n")
    assert health()["status"] == "current"
    attempt.write_text(f"failed {recent + 1}\n")
    failed = health()
    assert failed["status"] == "last_attempt_failed"
    assert failed["last_success_at"]


def test_vercel_uses_integrated_postgres_with_the_psycopg_driver(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://postgres:local@postgres:5432/tera")
    monkeypatch.setenv("POSTGRES_URL", "postgres://postgres.tera:placeholder@aws-test.pooler.supabase.com:6543/postgres?pgbouncer=true&supa=provider-routing&connect_timeout=8")
    settings.cache_clear()
    try:
        assert settings().database_url == (
            "postgresql+psycopg://postgres.tera:placeholder@aws-test.pooler.supabase.com:6543/postgres?connect_timeout=8&sslmode=require"
        )
    finally:
        settings.cache_clear()


def test_vercel_requires_a_hosted_database(monkeypatch):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DATABASE_URL", "sqlite:////tmp/tera.db")
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="requires a hosted PostgreSQL"):
            settings()
    finally:
        settings.cache_clear()


@pytest.mark.parametrize(("key", "value"), [
    ("ENVIRONMENT", "production"),
    ("TESTING", "false"),
    ("DATABASE_URL", "postgresql://fixture@localhost/tera"),
    ("PUBLIC_EMERGENCY_INTAKE_ENABLED", "true"),
    ("POLICE_GATEWAY_URL", "https://fixture.invalid/police"),
])
def test_police_drill_refuses_live_or_unisolated_settings(monkeypatch, key, value):
    monkeypatch.setenv("POLICE_ALERT_DRILL_ENABLED", "true")
    monkeypatch.setenv("TESTING", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql://fixture@localhost/tera_police_test")
    monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError, match="Police alert drills require"):
        settings.__wrapped__()
