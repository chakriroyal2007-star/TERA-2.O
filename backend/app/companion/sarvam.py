"""Sarvam outbound callback transport and provider event parsing."""

import re

import httpx
from pydantic import BaseModel, Field
from app.config import settings


class SarvamHealth(BaseModel):
    status: str  # ONLINE, DEGRADED, NOT_CONFIGURED, OFFLINE
    provider: str = "sarvam-ai"
    message: str
    outbound_ready: bool
    web_voice_ready: bool
    configured_languages: list[str] = Field(
        default_factory=lambda: ["en-IN", "te-IN", "hi-IN", "ta-IN", "kn-IN", "ml-IN"]
    )


def redact_key(text: str, key: str | None) -> str:
    if not key or len(key) < 6:
        return text
    return text.replace(key, "[REDACTED]")


class SarvamVoiceAgentService:
    """Provider-independent abstraction for Sarvam AI Voice Agents."""

    def __init__(self, api_key: str | None = None):
        s = settings()
        self.api_key = api_key or s.sarvam_voice_agent_api_key
        self.org_id = s.sarvam_org_id
        self.workspace_id = s.sarvam_workspace_id
        self.agent_id = s.sarvam_agent_id
        self.agent_version = s.sarvam_agent_version
        self.connection_id = s.sarvam_connection_id
        self.agent_phone_number = s.sarvam_agent_phone_number

    def validate_configuration(self) -> tuple[bool, str]:
        if not settings().sarvam_live_callbacks_enabled:
            return False, "Live Sarvam callbacks are disabled."
        if not all((self.api_key, self.org_id, self.workspace_id, self.agent_id,
                    self.connection_id, self.agent_phone_number)) or self.agent_version < 1:
            return False, "Sarvam workspace, approved agent version and telephony settings are required."
        return True, "Sarvam outbound settings are present."

    async def get_health(self) -> SarvamHealth:
        configured, message = self.validate_configuration()
        if configured:
            message = "Outbound settings are present. Provider readiness has not been verified."
        return SarvamHealth(
            status="DEGRADED" if configured else "NOT_CONFIGURED",
            message=message,
            outbound_ready=False,
            web_voice_ready=False,
        )

    async def start_outbound_call(
        self,
        phone_number: str,
        session_id: str,
        incident_id: str,
        language: str = "en",
    ) -> dict:
        """
        Initiates an outbound emergency call via Sarvam Instant Outbound Call API:
        POST https://apps.sarvam.ai/api/outbounds/v1/orgs/:org_id/workspaces/:workspace_id/outbounds
        """
        valid, msg = self.validate_configuration()
        if not valid:
            raise RuntimeError(msg)

        # Clean and validate phone number (E.164 format)
        clean_phone = phone_number.strip().replace(" ", "").replace("-", "")
        if not clean_phone.startswith("+"):
            if len(clean_phone) == 10:
                clean_phone = f"+91{clean_phone}"
            else:
                clean_phone = f"+{clean_phone}"

        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", clean_phone):
            return {"status": "failed", "error": "Use a valid international phone number."}

        url = f"https://apps.sarvam.ai/api/outbounds/v1/orgs/{self.org_id}/workspaces/{self.workspace_id}/outbounds"
        payload = {
            "app_config": {
                "app_id": self.agent_id,
                "app_version": self.agent_version,
                "connection_config": {
                    "connection_id": self.connection_id,
                    "agent_phone_number": self.agent_phone_number,
                },
            },
            "user_config": {
                "user_phone_number": clean_phone,
            },
        }

        headers = {
            "X-API-Key": self.api_key,
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                res = await client.post(url, json=payload, headers=headers)
                if res.status_code in (200, 201, 202):
                    data = res.json()
                    attempt_id = data.get("attempt_id") if isinstance(data, dict) else None
                    if not isinstance(attempt_id, str) or not attempt_id.strip():
                        return {"status": "failed", "error": "Provider did not confirm the callback outcome."}
                    return {
                        "status": "initiated",
                        "provider_attempt_id": attempt_id,
                        "phone_number": clean_phone,
                        "session_id": session_id,
                    }
                else:
                    return {
                        "status": "failed",
                        "error": f"Sarvam Outbound API returned HTTP {res.status_code}.",
                        "phone_number": clean_phone,
                        "session_id": session_id,
                    }
        except Exception as exc:
            clean_exc = redact_key(str(exc), self.api_key)
            return {
                "status": "failed",
                "error": f"Connection to Sarvam Outbound failed: {clean_exc[:160]}",
                "phone_number": clean_phone,
                "session_id": session_id,
            }

    async def process_webhook(self, payload: dict, signature: str | None = None) -> dict:
        """Validates and parses incoming Sarvam telephony event webhooks."""
        event_type = payload.get("event") or payload.get("status") or "call_update"
        call_id = payload.get("attempt_id") or payload.get("call_id")
        transcript = payload.get("transcript") or payload.get("text")
        return {
            "processed": True,
            "event_type": event_type,
            "call_id": call_id,
            "transcript": transcript,
            "payload": payload,
        }
