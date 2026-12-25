from fastapi import HTTPException
from sqlalchemy import func, select

from app.models import TranscriptCorrection


def transcript_revision(db, transcript):
    return db.scalar(select(func.max(TranscriptCorrection.revision)).where(
        TranscriptCorrection.transcript_id == transcript.id,
    )) or 0


def check_transcript_revision(db, transcript, expected):
    if expected is not None and expected != transcript_revision(db, transcript):
        raise HTTPException(409, "The transcript changed in another tab. Reload the draft before submitting.")


def save_transcript_correction(db, transcript, text, *, source, expected_revision=None):
    """Record a correction while the caller holds the recording lock."""
    text = text.strip()
    if not text:
        raise HTTPException(422, "Enter a corrected transcript")
    revision = transcript_revision(db, transcript)
    effective_text = transcript.corrected_transcript or transcript.original_transcript
    if text == effective_text:
        return revision
    if expected_revision is not None and expected_revision != revision:
        raise HTTPException(409, "The transcript changed in another tab. Reload the draft before editing it.")
    revision += 1
    db.add(TranscriptCorrection(
        transcript_id=transcript.id, revision=revision, previous_text=effective_text,
        corrected_text=text, source=source,
    ))
    transcript.corrected_transcript = text
    return revision


def correction_history(db, transcript):
    rows = db.scalars(select(TranscriptCorrection).where(TranscriptCorrection.transcript_id == transcript.id)
                      .order_by(TranscriptCorrection.revision.desc()).limit(25))
    return [{
        "revision": row.revision, "created_at": row.created_at,
        "previous_text": row.previous_text, "corrected_text": row.corrected_text, "source": row.source,
    } for row in rows]


def transcript_context(text, history):
    return "\n".join((text, *(item["content"] for item in history if item["speaker"] == "citizen")))
