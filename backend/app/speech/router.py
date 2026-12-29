from hashlib import sha256
import math
import secrets
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request, Response
from fastapi.responses import Response as FastApiResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import select, text
from app.config import media_storage_is_ephemeral, settings
from app.db import get_db
from app.models import (
    Incident,
    Ambulance,
    Mission,
    Event,
    Report,
    VoiceRecording,
    TranscriptionJob,
    Transcript,
    IncidentExtraction,
    Evidence,
    IncidentStatusHistory,
    TrackingSummaryReceipt,
    now,
)
from app.security import roles, limited, digest, identity
from app.public_intake import require_public_intake
from app.workflow import (
    tracked, get_incident, record, generate_case_id, public_submission_coverage, submission_tracking_code,
    public_tracking_milestones, public_hospital_coordination, published_tracking_updates, incident_events,
)
from .provider import get_speech_provider, ProviderHealth
from .storage import save_audio, load_audio, stream_audio
from .extraction import ExtractedIncident
from .report import generate_incident_pdf
from .public_report import generate_tracking_summary
from .intelligence import extract_context
from .access import STAFF_ROLES, has_draft_access, issue_draft_access, require_draft

from .corrections import check_transcript_revision, correction_history, save_transcript_correction, transcript_context, transcript_revision

router = APIRouter(tags=["Speech and Voice Operations"])


class CorrectTranscriptRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    corrected_transcript: str = Field(min_length=1, max_length=10000)
    expected_revision: int | None = Field(default=None, ge=0)


class TranscribeRequest(BaseModel):
    language: str | None = Field(default=None, max_length=10)


class VoiceExtractRequest(BaseModel):
    recording_id: str | None = None
    transcript: str | None = Field(default=None, max_length=10000)
    language: str | None = None


class VoiceFollowUp(BaseModel):
    message: str = Field(min_length=1, max_length=3000)


@router.post("/voice/recordings/{recording_id}/follow-up")
async def voice_follow_up(recording_id: str, data: VoiceFollowUp, request: Request, db=Depends(get_db)):
    limited("voice-follow-up:" + request.client.host, 60, 3600)
    require_draft(db, recording_id, request, lock=True)
    tr = db.scalar(select(Transcript).where(Transcript.recording_id == recording_id))
    ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == recording_id))
    if not tr or not ext:
        raise HTTPException(404, "Transcript not found")
    history = list(ext.extracted_json.get("conversation", []))
    if len(history) >= 40:
        raise HTTPException(422, "Please review and submit the report before adding more messages")
    history.append({"speaker": "citizen", "content": data.message, "created_at": now().isoformat()})
    context = transcript_context(tr.corrected_transcript or tr.original_transcript, history)
    result = await extract_context(context, tr.detected_language)
    reply = " ".join(result.follow_up_questions) or "The report has been updated. Review the fields and submit when ready."
    history.append({"speaker": "assistant", "content": reply, "created_at": now().isoformat()})
    ext.extracted_json = {**result.model_dump(), "conversation": history}
    db.commit()
    return {"extraction": ext.extracted_json, "reply": reply}


class VoiceIncidentSubmit(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    recording_id: str
    category: Literal["medical", "road_collision", "fire", "disaster", "other"]
    description: str = Field(min_length=10, max_length=5000)
    address: str = Field(min_length=3, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    corrected_transcript: str | None = Field(default=None, max_length=10000)
    expected_transcript_revision: int | None = Field(default=None, ge=0)
    confirmed_extraction: dict = Field(default_factory=dict)
    casualties_count: int | None = Field(default=None, ge=0, le=100000)
    injuries_description: str | None = None
    severity: Literal["low", "medium", "high", "critical"] | None = None
    detected_language: str | None = None
    english_translation: str | None = None
    vehicles_involved: str | None = None
    immediate_hazards: str | None = None
    requested_assistance: str | None = None
    citizen_contact: str | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, min_length=16, max_length=64)


@router.get("/speech/health", response_model=ProviderHealth)
@router.get("/voice/health", response_model=ProviderHealth)
async def speech_health():
    """
    Check speech provider configuration, connectivity, and dependencies truthfully.
    Never reports ONLINE if API keys or provider dependencies are missing.
    """
    if media_storage_is_ephemeral():
        return ProviderHealth(
            status="OFFLINE", provider=settings().speech_provider,
            message="Recording storage is unavailable. Use the manual report form.",
            audio_processing_ready=False, ffmpeg_available=False,
        )
    provider = get_speech_provider()
    return await provider.get_health()


@router.post("/voice/extract", response_model=ExtractedIncident, dependencies=[Depends(require_public_intake)])
async def voice_extract(data: VoiceExtractRequest, request: Request, db=Depends(get_db)):
    """Extract structured emergency fields from spoken transcript."""
    limited("voice-extract:" + request.client.host, 60, 3600)
    text = (data.transcript or "").strip()
    rec_id = data.recording_id
    lang = data.language
    existing = None
    history = []
    if rec_id:
        require_draft(db, rec_id, request, lock=True)
        tr = db.scalar(select(Transcript).where(Transcript.recording_id == rec_id))
        if not tr:
            raise HTTPException(404, "Transcript not found")
        if text and text != (tr.corrected_transcript or tr.original_transcript):
            raise HTTPException(422, "Save text edits using the transcript correction action")
        text = tr.corrected_transcript or tr.original_transcript
        lang = lang or tr.detected_language
        existing = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == rec_id))
        history = existing.extracted_json.get("conversation", []) if existing else []
    if not text:
        raise HTTPException(422, "Please provide recording_id or transcript")

    extracted = await extract_context(transcript_context(text, history), lang)
    if rec_id:
        data_with_history = {**extracted.model_dump(), "conversation": history}
        if existing:
            existing.extracted_json = data_with_history
        else:
            db.add(IncidentExtraction(recording_id=rec_id, transcript_id=tr.id, extracted_json=data_with_history))
        db.commit()
    return extracted


@router.post("/voice/transcribe", dependencies=[Depends(require_public_intake)])
async def voice_transcribe(
    request: Request,
    response: FastApiResponse,
    file: UploadFile = File(...),
    language: str = Form("auto"),
    db=Depends(get_db),
):
    """Persist, transcribe, and extract one browser voice report.

    The provider credential is intentionally used only on this server.  A
    failed provider call leaves a visible failed recording for support rather
    than a fake client-side recording id that cannot be submitted later.
    """
    limited("voice-transcribe:" + request.client.host, 300, 3600)
    data = await file.read()
    mime = file.content_type or "audio/webm"
    storage_ref, filename, file_size, checksum = save_audio(data, mime)
    rec = VoiceRecording(
        storage_reference=storage_ref,
        original_filename=filename,
        mime_type=mime,
        file_size=file_size,
        duration=0.0,
        checksum=checksum,
        recording_status="uploaded",
    )
    db.add(rec)
    db.flush()

    provider = get_speech_provider()
    try:
        trans_res = await provider.transcribe(data, mime, language if language != "auto" else None)
    except HTTPException:
        rec.recording_status = "failed"
        db.commit()
        raise
    except ValueError as exc:
        rec.recording_status = "failed"
        db.commit()
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        rec.recording_status = "failed"
        db.commit()
        err_msg = str(exc)
        if "No clear speech" in err_msg or "too short" in err_msg or "Failed to read" in err_msg or "Invalid file" in err_msg:
            raise HTTPException(422, "Audio could not be transcribed. Speak clearly into the microphone and try again.") from exc
        raise HTTPException(
            503,
            "Voice transcription is temporarily unavailable. Please re-record, try again shortly, or use the text report.",
        ) from exc

    if not trans_res.text.strip():
        rec.recording_status = "failed"
        db.commit()
        raise HTTPException(
            422,
            "No speech could be recognized. Speak closer to the microphone and try again.",
        )

    audio_duration = trans_res.metadata.get("duration") or trans_res.metadata.get("duration_sec")
    if isinstance(audio_duration, (int, float)) and math.isfinite(audio_duration) and 0 < audio_duration <= 3600:
        rec.duration = audio_duration

    tr = Transcript(
        recording_id=rec.id,
        original_transcript=trans_res.text,
        detected_language=trans_res.detected_language,
        confidence=trans_res.confidence,
        provider=trans_res.provider,
        provider_metadata=trans_res.metadata,
    )
    db.add(tr)

    db.flush()
    extracted = await extract_context(trans_res.text, trans_res.detected_language)
    ext = IncidentExtraction(
        recording_id=rec.id,
        transcript_id=tr.id,
        extracted_json=extracted.model_dump(),
        extraction_status="extracted",
    )
    db.add(ext)
    rec.recording_status = "transcribed"
    issue_draft_access(rec, response)
    db.commit()

    return {
        "recording_id": rec.id,
        "transcript": tr.original_transcript,
        "transcript_revision": 0,
        "detected_language": tr.detected_language,
        "confidence": tr.confidence,
        "provider": tr.provider,
        "extraction": extracted.model_dump(),
    }


@router.post("/speech/recordings", status_code=201)
async def upload_recording(
    request: Request,
    response: FastApiResponse,
    file: UploadFile = File(...),
    duration: float = Form(0.0),
    db=Depends(get_db),
):
    """
    Accepts raw audio recorded via browser microphone, validates format and size,
    computes SHA-256 checksum, and persists to durable storage and PostgreSQL.
    """
    limited("speech-record:" + request.client.host, 300, 3600)
    data = await file.read()
    mime = file.content_type or "audio/webm"

    storage_ref, filename, file_size, checksum = save_audio(data, mime)

    recording = VoiceRecording(
        storage_reference=storage_ref,
        original_filename=filename,
        mime_type=mime,
        file_size=file_size,
        duration=max(duration, 0.0),
        checksum=checksum,
        recording_status="uploaded",
    )
    db.add(recording)
    db.flush()
    issue_draft_access(recording, response)
    db.commit()

    return {
        "id": recording.id,
        "duration": recording.duration,
        "mime_type": recording.mime_type,
        "file_size": recording.file_size,
        "checksum": recording.checksum,
        "recording_status": recording.recording_status,
        "created_at": recording.created_at,
    }


def readable_recording(db, recording_id, request, *, allow_submitted_metadata=False):
    recording = db.get(VoiceRecording, recording_id)
    if recording:
        if has_draft_access(recording, request) and (not recording.incident_id or allow_submitted_metadata):
            return recording
        if recording.incident_id and request.cookies.get("tera_access"):
            user, _ = identity(request.cookies["tera_access"], db)
            if user.role in STAFF_ROLES:
                get_incident(db, recording.incident_id, user)
                return recording
    raise HTTPException(404, "Voice recording not found")


@router.get("/speech/recordings/{recording_id}")
def get_recording_metadata(recording_id: str, request: Request, response: FastApiResponse, db=Depends(get_db)):
    rec = readable_recording(db, recording_id, request, allow_submitted_metadata=True)
    response.headers["Cache-Control"] = "no-store"
    return {
        "id": rec.id,
        "incident_id": rec.incident_id,
        "duration": rec.duration,
        "mime_type": rec.mime_type,
        "file_size": rec.file_size,
        "checksum": rec.checksum,
        "recording_status": rec.recording_status,
        "created_at": rec.created_at,
    }


@router.get("/speech/recordings/{recording_id}/audio")
def stream_recording_audio(recording_id: str, request: Request, db=Depends(get_db)):
    """Streams the recorded audio for HTML5 audio playback with Range request support."""
    rec = readable_recording(db, recording_id, request)
    range_header = request.headers.get("range")
    response = stream_audio(rec.storage_reference, rec.mime_type, range_header)
    response.headers["Cache-Control"] = "no-store"
    return response


@router.post("/speech/recordings/{recording_id}/transcribe")
async def transcribe_recording(
    recording_id: str,
    request: Request,
    payload: TranscribeRequest | None = None,
    db=Depends(get_db),
):
    """
    Executes speech-to-text transcription via the configured SpeechProvider,
    persists original transcript, and triggers structured incident extraction.
    """
    rec = require_draft(db, recording_id, request, lock=True)
    existing_transcript = db.scalar(select(Transcript).where(Transcript.recording_id == rec.id))
    existing_extraction = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == rec.id))
    if existing_transcript and existing_extraction:
        previous_job = db.scalar(select(TranscriptionJob).where(
            TranscriptionJob.recording_id == rec.id, TranscriptionJob.status == "completed",
        ).order_by(TranscriptionJob.created_at.desc()).limit(1))
        return {
            "recording_id": rec.id, "job_id": previous_job.id if previous_job else None,
            "status": "completed", "original_transcript": existing_transcript.original_transcript,
            "transcript_revision": transcript_revision(db, existing_transcript),
            "correction_history": correction_history(db, existing_transcript),
            "corrected_transcript": existing_transcript.corrected_transcript,
            "detected_language": existing_transcript.detected_language, "confidence": existing_transcript.confidence,
            "provider": existing_transcript.provider, "extraction": existing_extraction.extracted_json,
        }

    provider = get_speech_provider()
    lang = payload.language if payload else None

    # Track transcription job
    job = TranscriptionJob(
        recording_id=rec.id,
        provider=getattr(provider, "provider", settings().speech_provider or "speech"),
        language=lang or settings().speech_provider_language or "en",
        status="processing",
    )
    db.add(job)
    db.flush()

    try:
        if existing_transcript:
            tr = existing_transcript
        else:
            audio_bytes, mime = load_audio(rec.storage_reference)
            res = await provider.transcribe(audio_bytes, mime, lang)
            tr = Transcript(
                recording_id=rec.id,
                original_transcript=res.text,
                detected_language=res.detected_language,
                confidence=res.confidence,
                provider=res.provider,
                provider_metadata=res.metadata,
            )
            db.add(tr)
            db.flush()
        rec.recording_status = "transcribed"
        job.status = "completed"
        job.completed_at = now()
        extraction_data = await extract_context(tr.corrected_transcript or tr.original_transcript, tr.detected_language)
        existing_extraction = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == rec.id))
        if existing_extraction:
            existing_extraction.extracted_json = extraction_data.model_dump()
            ext = existing_extraction
        else:
            ext = IncidentExtraction(
                recording_id=rec.id,
                transcript_id=tr.id,
                extracted_json=extraction_data.model_dump(),
                extraction_status="extracted",
                user_confirmed=False,
            )
            db.add(ext)

        db.commit()

        return {
            "recording_id": rec.id,
            "job_id": job.id,
            "status": "completed",
            "original_transcript": tr.original_transcript,
            "transcript_revision": transcript_revision(db, tr),
            "correction_history": correction_history(db, tr),
            "corrected_transcript": tr.corrected_transcript,
            "detected_language": tr.detected_language,
            "confidence": tr.confidence,
            "provider": tr.provider,
            "extraction": ext.extracted_json,
        }
    except Exception as exc:
        job.status = "failed"
        db.rollback()
        failed_recording = require_draft(db, recording_id, request, lock=True)
        failed_recording.recording_status = "failed"
        db.add(TranscriptionJob(recording_id=recording_id, provider=getattr(provider, "provider", settings().speech_provider),
                                language=lang or "en", status="failed", error_message="Speech provider failure"))
        db.commit()
        raise HTTPException(502, "Speech transcription failed. Retry or continue with a text report.") from exc


@router.get("/speech/jobs/{job_id}")
def get_transcription_job(job_id: str, request: Request, response: FastApiResponse, db=Depends(get_db)):
    job = db.get(TranscriptionJob, job_id)
    if not job:
        raise HTTPException(404, "Transcription job not found")
    readable_recording(db, job.recording_id, request)
    response.headers["Cache-Control"] = "no-store"
    return {
        "id": job.id,
        "recording_id": job.recording_id,
        "provider": job.provider,
        "status": job.status,
        "error_message": job.error_message,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
    }


@router.get("/speech/transcripts/{recording_id}")
def get_transcript(recording_id: str, request: Request, response: FastApiResponse, db=Depends(get_db)):
    readable_recording(db, recording_id, request)
    response.headers["Cache-Control"] = "no-store"
    tr = db.scalar(select(Transcript).where(Transcript.recording_id == recording_id))
    if not tr:
        raise HTTPException(404, "Transcript not found for this recording")
    ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == recording_id))
    return {
        "id": tr.id,
        "recording_id": tr.recording_id,
        "original_transcript": tr.original_transcript,
        "transcript_revision": transcript_revision(db, tr),
        "correction_history": correction_history(db, tr),
        "corrected_transcript": tr.corrected_transcript,
        "detected_language": tr.detected_language,
        "confidence": tr.confidence,
        "provider": tr.provider,
        "created_at": tr.created_at,
        "extraction": ext.extracted_json if ext else None,
        "user_confirmed": ext.user_confirmed if ext else False,
    }


@router.post("/speech/transcripts/{recording_id}/correct")
async def correct_transcript(recording_id: str, data: CorrectTranscriptRequest, request: Request, db=Depends(get_db)):
    """Allows user to correct errors in the transcript before final submission."""
    require_draft(db, recording_id, request, lock=True)
    tr = db.scalar(select(Transcript).where(Transcript.recording_id == recording_id))
    if not tr:
        raise HTTPException(404, "Transcript not found")
    revision = save_transcript_correction(db, tr, data.corrected_transcript, source="review",
                                          expected_revision=data.expected_revision)

    # Re-extract the corrected original together with later citizen clarifications.
    ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == recording_id))
    history = ext.extracted_json.get("conversation", []) if ext else []
    context = transcript_context(tr.corrected_transcript or tr.original_transcript, history)
    ext_data = await extract_context(context, tr.detected_language)
    payload = {**ext_data.model_dump(), "conversation": history}
    if ext:
        ext.extracted_json = payload
    else:
        db.add(IncidentExtraction(recording_id=recording_id, transcript_id=tr.id, extracted_json=payload))

    db.commit()
    return {
        "recording_id": recording_id,
        "original_transcript": tr.original_transcript,
        "corrected_transcript": tr.corrected_transcript,
        "transcript_revision": revision,
        "correction_history": correction_history(db, tr),
        "extraction": payload,
    }


@router.post("/speech/transcripts/{recording_id}/extract")
async def extract_from_transcript(recording_id: str, request: Request, db=Depends(get_db)):
    """Re-runs incident field extraction."""
    require_draft(db, recording_id, request, lock=True)
    tr = db.scalar(select(Transcript).where(Transcript.recording_id == recording_id))
    if not tr:
        raise HTTPException(404, "Transcript not found")
    text = tr.corrected_transcript or tr.original_transcript
    ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == recording_id))
    history = ext.extracted_json.get("conversation", []) if ext else []
    text = transcript_context(text, history)
    ext_data = await extract_context(text, tr.detected_language)
    if ext:
        ext.extracted_json = {**ext_data.model_dump(), "conversation": history}
    else:
        ext = IncidentExtraction(
            recording_id=recording_id,
            transcript_id=tr.id,
            extracted_json=ext_data.model_dump(),
        )
        db.add(ext)
    db.commit()
    return ext.extracted_json


@router.post("/public/voice-incidents", status_code=201)
def submit_voice_incident(data: VoiceIncidentSubmit, request: Request, db=Depends(get_db)):
    """
    Finalizes the voice incident submission:
    Creates PostgreSQL Incident, links voice recording, transcript, extraction,
    records timeline event, and issues private tracking code.
    """
    limited("incident:" + request.client.host, 300, 3600)
    rec = require_draft(db, data.recording_id, request, lock=True, allow_submitted=True)

    # Idempotency check
    if data.idempotency_key:
        try:
            if db.bind and db.bind.dialect.name == "postgresql":
                db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": data.idempotency_key})
        except Exception:
            pass
        existing = db.scalar(select(Incident).where(Incident.idempotency_key == data.idempotency_key))
        if existing:
            if rec.incident_id != existing.id:
                raise HTTPException(409, "This submission key belongs to a different report")
            return {
                "id": existing.id,
                "case_id": existing.case_id,
                "tracking_code": submission_tracking_code(existing, data.idempotency_key),
                "status": existing.status,
                "category": existing.category,
                "duplicate": True,
            }

    if rec.incident_id:
        raise HTTPException(409, "This voice draft has already been submitted")

    intake_coverage = public_submission_coverage(db, data.latitude, data.longitude, data.category)
    tracking_code = "TRK-" + (digest("tracking:" + data.idempotency_key) if data.idempotency_key else secrets.token_urlsafe(24))
    case_id = generate_case_id(db)

    incident = Incident(
        case_id=case_id,
        idempotency_key=data.idempotency_key,
        tracking_hash=digest(tracking_code),
        category=data.category,
        description=data.description.strip(),
        address=data.address.strip(),
        latitude=data.latitude,
        longitude=data.longitude,
        status="reported",
        intake_coverage=intake_coverage,
        priority=data.severity or "unassessed",
        detected_language=data.detected_language or "en",
        english_translation=data.english_translation,
        casualties_count=data.casualties_count,
        injuries_description=data.injuries_description,
        vehicles_involved=data.vehicles_involved,
        immediate_hazards=data.immediate_hazards,
        requested_assistance=data.requested_assistance,
        citizen_contact=data.citizen_contact,
    )
    db.add(incident)
    db.flush()

    # Link voice recording
    rec.incident_id = incident.id
    rec.recording_status = "completed"

    # Link transcript
    tr = db.scalar(select(Transcript).where(Transcript.recording_id == rec.id))
    if tr:
        check_transcript_revision(db, tr, data.expected_transcript_revision)
        if data.corrected_transcript:
            save_transcript_correction(db, tr, data.corrected_transcript, source="submission")
        if data.detected_language:
            tr.detected_language = data.detected_language

    # Link extraction
    ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == rec.id))
    if ext:
        ext.incident_id = incident.id
        ext.user_confirmed = True
        if data.confirmed_extraction:
            try:
                confirmed = ExtractedIncident.model_validate({**ext.extracted_json, **data.confirmed_extraction})
            except ValidationError as exc:
                raise HTTPException(422, "Please check the confirmed extraction fields") from exc
            ext.extracted_json = {**ext.extracted_json, **confirmed.model_dump(
                exclude={"source_transcript", "extraction_provider"},
            )}

    # Link any evidence uploaded
    if data.evidence_ids:
        for eid in data.evidence_ids:
            ev = db.scalar(select(Evidence).where(Evidence.id == eid).with_for_update())
            if not ev or ev.incident_id is not None:
                raise HTTPException(409, "Evidence is missing or already attached to a report")
            ev.incident_id = incident.id

    db.add(Report(incident_id=incident.id, text=data.description))
    db.add(
        IncidentStatusHistory(
            incident_id=incident.id,
            previous_status="",
            new_status="reported",
            notes="Citizen voice report submitted",
        )
    )

    # Record operational event & audit
    record(
        db,
        "incident.voice_reported",
        incident,
        case_id=case_id,
        has_voice=True,
        recording_id=rec.id,
        duration=rec.duration,
        category=incident.category,
    )

    # Generate PDF
    try:
        pdf_bytes = generate_incident_pdf(
            incident=incident,
            voice_recording=rec,
            transcript=tr,
            extraction=ext,
        )
        pdf_dir = Path(settings().recordings_dir) / "reports"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        pdf_file = pdf_dir / f"{case_id}.pdf"
        pdf_file.write_bytes(pdf_bytes)
        incident.pdf_path = str(pdf_file)
    except Exception:
        pass

    db.commit()

    return {
        "id": incident.id,
        "case_id": case_id,
        "tracking_code": tracking_code,
        "status": incident.status,
        "category": incident.category,
        "recording_id": rec.id,
        "pdf_url": f"/api/v1/public/track/{tracking_code}/report",
        "message": "Emergency voice report successfully created and queued for dispatch.",
    }


@router.get("/incidents/{id}/voice")
def get_incident_voice(
    id: str,
    user=Depends(roles("admin", "operator", "responder", "hospital", "analyst")),
    db=Depends(get_db),
):
    """Fetches voice recording, transcript, and extraction details for operators."""
    get_incident(db, id, user)
    rec = db.scalar(select(VoiceRecording).where(VoiceRecording.incident_id == id))
    if not rec:
        extraction = db.scalar(select(IncidentExtraction).where(
            IncidentExtraction.incident_id == id, IncidentExtraction.recording_id.is_(None),
            IncidentExtraction.user_confirmed.is_(True),
        ).order_by(IncidentExtraction.created_at.desc()).limit(1))
        if extraction and extraction.extracted_json.get("intake_source") in ("typed", "browser_speech"):
            fields = extraction.extracted_json
            return {"has_voice": False, "guided_intake": {
                "source": fields["intake_source"], "text": fields.get("source_transcript"),
                "total_people": fields.get("total_people"), "safe_people": fields.get("safe_people"),
                "assistance_needed": fields.get("assistance_needed"),
            }}
        return {"has_voice": False}

    tr = db.scalar(select(Transcript).where(Transcript.recording_id == rec.id))
    ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == rec.id))

    return {
        "has_voice": True,
        "recording": {
            "id": rec.id,
            "duration": rec.duration,
            "mime_type": rec.mime_type,
            "file_size": rec.file_size,
            "checksum": rec.checksum,
            "created_at": rec.created_at,
            "audio_url": f"/api/v1/speech/recordings/{rec.id}/audio",
        },
        "transcript": {
            "original": tr.original_transcript if tr else None,
            "corrected": tr.corrected_transcript if tr else None,
            "language": tr.detected_language if tr else None,
            "confidence": tr.confidence if tr else None,
            "provider": tr.provider if tr else None,
        }
        if tr
        else None,
        "extraction": ext.extracted_json if ext else None,
        "user_confirmed": ext.user_confirmed if ext else False,
    }


@router.get("/incidents/{id}/audio")
def get_incident_audio_stream(
    id: str,
    request: Request,
    user=Depends(roles("admin", "operator", "responder", "hospital", "analyst")),
    db=Depends(get_db),
):
    """Authorized audio stream for an incident."""
    get_incident(db, id, user)
    rec = db.scalar(select(VoiceRecording).where(VoiceRecording.incident_id == id))
    if not rec:
        raise HTTPException(404, "No voice recording found for this incident")
    range_header = request.headers.get("range")
    return stream_audio(rec.storage_reference, rec.mime_type, range_header)


@router.get("/incidents/{id}/report")
def get_incident_pdf_report(
    id: str,
    request: Request,
    user=Depends(roles("admin", "operator", "responder", "hospital", "analyst")),
    db=Depends(get_db),
):
    """Generates and downloads a formal PDF report for the incident."""
    inc = get_incident(db, id, user)

    rec = db.scalar(select(VoiceRecording).where(VoiceRecording.incident_id == inc.id))
    tr = db.scalar(select(Transcript).where(Transcript.recording_id == rec.id)) if rec else None
    ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.incident_id == inc.id))
    events = incident_events(db, inc.id, user)
    reports = list(db.scalars(select(Report).where(Report.incident_id == inc.id).order_by(Report.created_at.asc())))

    pdf_bytes = generate_incident_pdf(
        incident=inc,
        voice_recording=rec,
        transcript=tr,
        extraction=ext,
        events=events,
        reports=reports,
    )

    filename = f"{inc.case_id or inc.id[:8].upper()}.pdf"
    return FastApiResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/public/track/{code}/report")
def get_public_tracking_pdf_report(code: str, request: Request, detail: Literal["summary", "reported"] = "summary", db=Depends(get_db)):
    """Download the limited incident summary authorized by private tracking."""
    limited("tracking-pdf:" + (request.client.host if request.client else "unknown"), 15, 60)
    incident = tracked(db, code)
    departed_missions = select(Event.payload["mission_id"].as_string()).where(
        Event.incident_id == incident.id, Event.kind == "mission.en_route",
    )
    ambulances = db.scalars(
        select(Ambulance.registration).join(Mission, Mission.ambulance_id == Ambulance.id)
        .where(Mission.incident_id == incident.id, Mission.id.in_(departed_missions))
        .distinct().order_by(Ambulance.registration)
    ).all()
    pdf_bytes = generate_tracking_summary(
        incident, public_tracking_milestones(db, incident.id),
        public_hospital_coordination(db, incident), published_tracking_updates(db, incident.id), ambulances,
        include_report=detail == "reported",
    )

    # Recheck authorization before recording the exact bytes issued to the caller.
    tracked(db, code, lock=True)
    checksum = sha256(pdf_bytes).hexdigest()
    if not find_summary_receipt(db, incident.id, checksum):
        db.add(TrackingSummaryReceipt(incident_id=incident.id, sha256=checksum))
    db.commit()

    filename = f"{incident.case_id or incident.id[:8].upper()}-{'report' if detail == 'reported' else 'summary'}.pdf"
    return FastApiResponse(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )



class TrackingSummaryVerification(BaseModel):
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


def find_summary_receipt(db, incident_id: str, checksum: str):
    return db.scalar(select(TrackingSummaryReceipt).where(
        TrackingSummaryReceipt.incident_id == incident_id,
        TrackingSummaryReceipt.sha256 == checksum,
    ))


@router.post("/public/track/{code}/report/verify")
def verify_tracking_summary(
    code: str, data: TrackingSummaryVerification, request: Request, response: Response, db=Depends(get_db),
):
    limited("tracking-pdf-verify:" + (request.client.host if request.client else "unknown"), 30, 60)
    response.headers["Cache-Control"] = "no-store"
    incident = tracked(db, code)
    receipt = find_summary_receipt(db, incident.id, data.sha256)
    return {"matches": receipt is not None, "issued_at": receipt.created_at if receipt else None}
