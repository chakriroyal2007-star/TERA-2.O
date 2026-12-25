from datetime import timedelta
from hmac import compare_digest
from secrets import token_urlsafe
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from app.config import settings
from app.models import VoiceRecording, now
from app.security import digest

DRAFT_LIFETIME = timedelta(days=2)
STAFF_ROLES = {"admin", "operator", "responder", "hospital", "analyst"}


def draft_cookie_name(recording_id):
    try:
        return "tera_voice_" + UUID(recording_id).hex
    except (TypeError, ValueError, AttributeError):
        raise HTTPException(404, "Voice recording not found") from None


def issue_draft_access(recording, response):
    token = token_urlsafe(32)
    recording.draft_access_hash = digest(token)
    recording.draft_access_expires_at = now() + DRAFT_LIFETIME
    response.set_cookie(
        draft_cookie_name(recording.id), token, max_age=int(DRAFT_LIFETIME.total_seconds()),
        path="/", secure=settings().cookie_secure, httponly=True, samesite="strict",
    )
    response.headers["Cache-Control"] = "no-store"


def has_draft_access(recording, request):
    if not recording.draft_access_hash or not recording.draft_access_expires_at:
        return False
    token = request.cookies.get(draft_cookie_name(recording.id))
    return bool(token and recording.draft_access_expires_at > now()
                and compare_digest(recording.draft_access_hash, digest(token)))


def require_draft(db, recording_id, request, *, lock=False, allow_submitted=False):
    recording = db.get(VoiceRecording, recording_id)
    if not recording or not has_draft_access(recording, request):
        raise HTTPException(404, "Voice recording not found")
    if lock:
        try:
            recording = db.scalar(select(VoiceRecording).where(VoiceRecording.id == recording_id)
                                  .with_for_update(nowait=True).execution_options(populate_existing=True))
        except OperationalError as exc:
            if getattr(exc.orig, "sqlstate", None) != "55P03":
                raise
            raise HTTPException(409, "This voice draft is being updated. Retry shortly.") from exc
        if not recording or not has_draft_access(recording, request):
            raise HTTPException(404, "Voice recording not found")
    if recording.incident_id and not allow_submitted:
        raise HTTPException(409, "This voice draft has already been submitted")
    return recording
