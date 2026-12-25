from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request
from sqlalchemy.orm import Session
from sqlalchemy import func, select
from app.config import settings
from app.db import get_db
from app.security import limited
from app.speech.provider import get_speech_provider
from app.models import ClinicalVideo, EmergencyProtocol, EmergencyProtocolVersion, now
from ..publication import published_versions, requires_clinical_publication
from ..sarvam import SarvamVoiceAgentService
from ..ai_service import AICompanionService
from ..schemas import SpeechRequest

router = APIRouter(prefix="/companion")


@router.get("/health")
async def companion_health(db: Session = Depends(get_db)):
    """Truthful health check verifying Sarvam AI connectivity and protocol readiness."""
    sarvam = SarvamVoiceAgentService()
    s_health = await sarvam.get_health()

    # Query approved protocol count
    approved_count = db.scalar(
        select(func.count()).select_from(EmergencyProtocol).where(
            EmergencyProtocol.status == "approved",
            published_versions().where(EmergencyProtocol.id == EmergencyProtocolVersion.protocol_id).exists(),
        )
    )
    has_protocols = bool(approved_count)
    speech_health = await get_speech_provider().get_health()
    config = settings()

    return {
        "status": (
            "ONLINE" if s_health.status == "ONLINE" and has_protocols and speech_health.status == "ONLINE"
            else "DEGRADED" if speech_health.status == "ONLINE" or has_protocols
            else s_health.status
        ),
        "transcription": speech_health.model_dump(),
        "intelligent_chat_configured": not requires_clinical_publication() and bool(config.openrouter_api_key or config.openai_api_key),
        "sarvam_voice_agent": s_health.model_dump(),
        "knowledge_base": {
            "status": "READY" if has_protocols else "EMPTY",
            "approved_protocols_count": approved_count or 0,
            "supported_languages": ["en", "te", "hi", "ta", "kn", "ml"],
        },
    }


def approved_videos():
    return select(ClinicalVideo).where(
        ClinicalVideo.approval_state == "approved",
        ClinicalVideo.review_due_at > now(),
    )


def published_video(video: ClinicalVideo) -> dict:
    return {
        "video_id": video.id, "title": video.title, "summary": video.summary,
        "language": video.language, "version": video.version, "source_url": video.source_url,
        "review_due_at": video.review_due_at,
        "watch_url": f"https://www.youtube.com/watch?v={video.youtube_id}",
        "embed_url": f"https://www.youtube-nocookie.com/embed/{video.youtube_id}?cc_lang_pref={video.language}&hl={video.language}",
    }


@router.get("/videos")
def list_verified_videos(language: str | None = None, db: Session = Depends(get_db)):
    """Return currently reviewed videos, optionally filtered by language."""
    query = approved_videos()
    if language:
        query = query.where(ClinicalVideo.language == language)
    records = db.scalars(query.order_by(ClinicalVideo.title, ClinicalVideo.version.desc())).all()
    return {"videos": [published_video(video) for video in records]}


@router.get("/videos/{video_id}")
def get_verified_video(video_id: str, db: Session = Depends(get_db)):
    video = db.scalar(approved_videos().where(ClinicalVideo.id == video_id))
    if video:
        return published_video(video)
    raise HTTPException(404, "Emergency video not found")


@router.post("/transcribe")
async def transcribe_speech(
    request: Request,
    file: UploadFile = File(...),
    language: str = Form("en"),
):
    """Use the same speech recognizer for emergency reports and the companion."""
    limited("companion-transcribe:" + request.client.host, 300, 3600)
    audio = await file.read()
    if not audio:
        raise HTTPException(422, "No audio was recorded. Record again or type your update.")
    provider = get_speech_provider()
    try:
        result = await provider.transcribe(audio, file.content_type or "audio/webm", language)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Voice recognition is unavailable. You can type your update.") from exc
    transcript = result.text.strip()
    if not transcript:
        raise HTTPException(422, "No speech was recognized. Record again or type your update.")
    return {"transcript": transcript, "language_code": result.detected_language, "provider": result.provider}


@router.post("/speech")
async def synthesize_speech(data: SpeechRequest):
    """Synthesizes emergency operator voice using Sarvam AI Bulbul TTS."""
    res = await AICompanionService.synthesize_speech(
        text=data.text,
        language=data.language,
    )
    return res
