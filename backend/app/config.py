import os
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import BaseModel, EmailStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class CampusAccessPoint(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    ambulance_entrance: str = Field(min_length=1, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class PoliceStation(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    organization_id: str = Field(min_length=1, max_length=36)
    name: str = Field(min_length=1, max_length=160)
    phone: str = Field(pattern=r"^\+[1-9]\d{7,14}$")
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    coverage_km: float = Field(gt=0, le=250)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:////tmp/tera.db"
    redis_url: str = "redis://redis:6379/0"
    secret_key: str = "tera-2-production-key-secret-938210481234"
    environment: str = "development"
    public_url: str = "http://localhost:8080"
    cors_origins: str = "http://localhost:8080,http://localhost:5173,http://127.0.0.1:8080,http://127.0.0.1:5173,http://localhost:3000,https://tera-project-dbms.vercel.app,https://tera2-three.vercel.app,https://tera-2.vercel.app,https://tera-2-0.vercel.app,https://tera-2-o.vercel.app,https://tera2.vercel.app"
    cookie_secure: bool = False
    dev_mode: bool = False
    demo_mode: bool = False
    hosted_workflow_demo: bool = False
    workflow_demo_db_project_ref: str = ""
    campus_access_points: list[CampusAccessPoint] = Field(default_factory=list, max_length=100)
    pilot_dispatch_enforced: bool = False
    public_emergency_intake_enabled: bool = False
    police_alert_drill_enabled: bool = False
    police_stations: list[PoliceStation] = Field(default_factory=list, max_length=2000)
    police_gateway_url: str = ""
    police_gateway_token: str = ""
    external_response_followup_minutes: int = Field(default=5, ge=1, le=120)
    dispatch_owner_acknowledgement_minutes: int = Field(default=2, ge=1, le=60)
    crew_acknowledgement_minutes: int = Field(default=3, ge=1, le=60)
    hospital_capacity_fresh_minutes: int = Field(default=30, ge=1, le=1440)
    hospital_reservation_minutes: int = Field(default=60, ge=5, le=240)
    referral_acknowledgement_minutes: int = Field(default=5, ge=1, le=120)
    backup_status_dir: str = ""
    backup_max_age_hours: int = Field(default=24, ge=1, le=720)
    dispatch_intake_backup_email: EmailStr | None = None
    dispatch_backup_desks: dict[str, EmailStr] | None = None
    safety_check_in_enabled: bool = False
    responder_email_notifications: bool = False
    responder_push_notifications: bool = False
    expo_push_access_token: str = ""
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_tls: bool = False
    mail_from: str = "TERA <no-reply@tera.local>"
    google_client_id: str = ""
    google_client_secret: str = ""

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id.strip() and self.google_client_secret.strip())

    s3_endpoint: str = ""
    s3_access_key: str = "tera-local"
    s3_secret_key: str = "tera-local-storage-secret"
    s3_session_token: str = ""
    s3_region: str = "us-east-1"
    s3_bucket: str = "tera-evidence"
    mfa_required_privileged: bool = False
    testing: bool = False
    # Speech Engine Configuration
    speech_provider: str = "sarvam"  # sarvam, whisper, google, offline
    speech_provider_api_key: str = ""
    speech_local_model_path: str = ""
    speech_provider_region: str = ""
    speech_provider_language: str = "en"
    speech_provider_endpoint: str = ""
    recordings_dir: str = "/tmp/tera_recordings"

    # Sarvam AI Voice Agent Configuration
    sarvam_api_key: str = ""
    # OpenRouter is the only LLM gateway used by the emergency companion.
    # OPENAI_* remains as a backwards-compatible local configuration alias.
    openrouter_api_key: str = ""
    openrouter_model: str = ""
    openai_api_key: str = ""
    openai_base_url: str = "https://openrouter.ai/api/v1"
    openai_model: str = "nvidia/nemotron-3.5-lightning:free"
    sarvam_live_callbacks_enabled: bool = False
    sarvam_voice_agent_api_key: str = ""
    sarvam_agent_version: int = 0
    sarvam_org_id: str = ""
    sarvam_workspace_id: str = ""
    sarvam_agent_id: str = ""
    sarvam_connection_id: str = ""
    sarvam_agent_phone_number: str = ""
    sarvam_webhook_secret: str = ""
    emergency_escalation_phone: str = "112"
    companion_max_callback_retries: int = 3
    captcha_provider: str = "none"
    captcha_site_key: str = ""
    captcha_secret_key: str = ""
    # Routing & ETA Service Configuration
    routing_provider: str = "osrm"  # osrm, google, mapbox, straight_line
    osrm_url: str = "http://osrm:5000"
    google_directions_api_key: str = ""
    mapbox_access_token: str = ""
    routing_cache_ttl: int = 300
    routing_timeout_seconds: float = 3.5
    routing_circuit_breaker_threshold: int = 3
    routing_circuit_breaker_reset_seconds: int = 60


class ConfigurationError(RuntimeError):
    pass


@lru_cache
def settings():
    s = Settings()
    if s.police_alert_drill_enabled and (
        s.environment != "development" or not s.testing
        or not urlsplit(s.database_url).path.endswith("_test")
        or os.getenv("VERCEL") or s.hosted_workflow_demo or s.public_emergency_intake_enabled
        or s.pilot_dispatch_enforced or s.police_gateway_url or s.police_gateway_token
    ):
        raise ConfigurationError("Police alert drills require a dedicated development test database and disabled live routing")
    if os.getenv("VERCEL"):
        configured = urlsplit(s.database_url)
        if configured.scheme == "sqlite" or configured.hostname in ("postgres", "localhost", "127.0.0.1", "::1"):
            hosted_database_url = os.environ.get("POSTGRES_URL")
            if not hosted_database_url:
                raise ConfigurationError("Vercel requires a hosted PostgreSQL connection")
            s.database_url = hosted_database_url
        parsed = urlsplit(s.database_url)
        if parsed.scheme not in ("postgres", "postgresql", "postgresql+psycopg") or not parsed.hostname:
            raise ConfigurationError("Vercel requires a hosted PostgreSQL connection")
        # Marketplace connection strings can include parameters for JavaScript drivers.
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        for key in ("pgbouncer", "connection_limit", "pool_timeout", "workaround", "supa"):
            query.pop(key, None)
        query.setdefault("sslmode", "require")
        s.database_url = urlunsplit(parsed._replace(scheme="postgresql+psycopg", query=urlencode(query)))
        if not s.public_url or "localhost" in s.public_url:
            s.public_url = "https://tera-2-0.vercel.app"
        if os.getenv("VERCEL_ENV") == "production":
            s.environment = "production"
            s.cookie_secure = True
    if len(s.secret_key) < 32:
        raise ConfigurationError("SECRET_KEY must contain at least 32 characters")
    if s.hosted_workflow_demo:
        deployment_host = os.getenv("VERCEL_URL", "")
        project_host = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "")
        database = urlsplit(s.database_url)
        project_ref = s.workflow_demo_db_project_ref
        if (
            os.getenv("VERCEL_ENV") != "production"
            or project_host != "tera-workflow-demo.vercel.app"
            or not deployment_host.endswith(".vercel.app")
            or not project_ref
            or not (database.hostname or "").endswith(".pooler.supabase.com")
            or database.username != f"postgres.{project_ref}"
            or s.s3_endpoint != f"https://{project_ref}.storage.supabase.co/storage/v1/s3"
            or not s.s3_bucket.startswith("tera-workflow-demo-")
            or s.public_emergency_intake_enabled
            or s.pilot_dispatch_enforced
        ):
            raise ConfigurationError("Hosted workflow demo requires its own protected project, database and storage")
        s.public_url = f"https://{project_host}"
        s.cors_origins = f"{s.public_url},https://{deployment_host}"
        s.redis_url = "redis://127.0.0.1:1/0"
        s.smtp_host = ""
        s.dispatch_backup_desks = None
        s.dispatch_intake_backup_email = None
        s.responder_email_notifications = False
        s.responder_push_notifications = False
        s.safety_check_in_enabled = False
        s.police_gateway_url = ""
        s.sarvam_live_callbacks_enabled = False
        s.sarvam_api_key = ""
        s.sarvam_voice_agent_api_key = ""
        s.speech_provider = "offline"
        s.openrouter_api_key = ""
        s.openai_api_key = ""
        s.routing_provider = "straight_line"
    if s.demo_mode and (s.environment != "development" or not s.database_url.rsplit("/", 1)[-1].endswith("_demo")):
        raise ConfigurationError("Demo mode requires development and a dedicated *_demo database")
    if s.environment == "production":
        if (s.safety_check_in_enabled or s.dispatch_backup_desks or s.dispatch_intake_backup_email) and (not s.smtp_host or not s.smtp_tls or not s.public_url.startswith("https://")):
            raise ConfigurationError("Safety check-ins and backup desk email require SMTP TLS and an HTTPS public URL in production")
        if s.responder_email_notifications and (not s.smtp_host or not s.smtp_tls):
            raise ConfigurationError("Responder notification email requires an SMTP host and TLS in production")
        if s.testing:
            raise ConfigurationError("Production mode refuses to start with TESTING=true")
        if not s.cookie_secure or not s.public_url.startswith("https://"):
            raise ConfigurationError("Production requires HTTPS and secure cookies")
        if s.dev_mode:
            raise ConfigurationError("Production mode refuses to start with DEV_MODE=true")
        placeholders = (
            "local-development",
            "replace-with",
            "change-this",
            "tera-local",
            "tera-2-production-key",
            "example",
        )
        for ph in placeholders:
            if ph in s.secret_key.lower():
                raise ConfigurationError(f"Production mode refuses to start with placeholder SECRET_KEY containing '{ph}'")
            if s.s3_endpoint and ph in s.s3_secret_key.lower():
                raise ConfigurationError(f"Production mode refuses to start with placeholder S3_SECRET_KEY containing '{ph}'")
            if ph in s.database_url.lower():
                raise ConfigurationError(f"Production mode refuses to start with placeholder DATABASE_URL password containing '{ph}'")
    return s


def media_storage_is_ephemeral() -> bool:
    return os.getenv("VERCEL") == "1" and not settings().s3_endpoint


def uses_public_intake_gate() -> bool:
    return settings().environment == "production" or os.getenv("VERCEL") == "1"


def is_production_intake_environment() -> bool:
    return settings().environment == "production" and (
        os.getenv("VERCEL") != "1" or os.getenv("VERCEL_ENV") == "production"
    )
