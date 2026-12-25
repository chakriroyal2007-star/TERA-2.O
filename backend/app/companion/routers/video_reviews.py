from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import AnyHttpUrl, BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import ClinicalVideo, now
from app.security import audit, roles

router = APIRouter(prefix="/companion/video-reviews")
staff = roles("admin")


class VideoDraft(BaseModel):
    slug: str = Field(max_length=100, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    version: int = Field(ge=1, le=2147483647)
    language: Literal["en", "hi", "te", "ta", "kn", "ml"]
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=4000)
    youtube_id: str = Field(pattern=r"^[A-Za-z0-9_-]{11}$")
    source_url: AnyHttpUrl

    @field_validator("source_url")
    @classmethod
    def require_https(cls, url):
        if url.scheme != "https" or url.username or url.password:
            raise ValueError("Use an HTTPS source URL without credentials")
        return url


class VideoReview(BaseModel):
    decision: Literal["approved", "rejected", "retired"]
    qualification: str = Field(min_length=1, max_length=200)
    review_due_at: datetime | None = None


def review_record(video: ClinicalVideo) -> dict:
    return {
        "id": video.id, "slug": video.slug, "version": video.version,
        "language": video.language, "title": video.title, "summary": video.summary,
        "youtube_id": video.youtube_id, "source_url": video.source_url,
        "author_id": video.author_id, "reviewer_id": video.reviewer_id,
        "reviewer_qualification": video.reviewer_qualification,
        "reviewed_at": video.reviewed_at, "review_due_at": video.review_due_at,
        "approval_state": video.approval_state,
    }


@router.get("")
def list_video_reviews(db: Session = Depends(get_db), user=Depends(staff)):
    return [review_record(video) for video in db.scalars(
        select(ClinicalVideo).order_by(ClinicalVideo.slug, ClinicalVideo.language, ClinicalVideo.version.desc())
    )]


@router.post("", status_code=201)
def create_video_draft(data: VideoDraft, db: Session = Depends(get_db), user=Depends(staff)):
    video = ClinicalVideo(**data.model_dump(mode="json"), author_id=user.id)
    db.add(video)
    try:
        db.flush()
        audit(db, "companion.video_draft_created", video.id, user=user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A draft or review already exists for this video version") from exc
    return review_record(video)


@router.post("/{video_id}")
def record_video_review(
    video_id: str, data: VideoReview, db: Session = Depends(get_db), user=Depends(staff),
):
    video = db.scalar(select(ClinicalVideo).where(ClinicalVideo.id == video_id).with_for_update())
    if video is None:
        raise HTTPException(404, "Video version not found")
    if video.author_id == user.id:
        raise HTTPException(403, "An independent reviewer is required")
    if not data.qualification.strip():
        raise HTTPException(422, "Record the reviewer's qualification")
    allowed = {"draft": ("approved", "rejected"), "approved": ("retired",)}
    if data.decision not in allowed.get(video.approval_state, ()):
        raise HTTPException(409, "Review decision is unavailable for this version")
    reviewed_at = now()
    due_at = data.review_due_at
    if data.decision == "approved" and (due_at is None or due_at.utcoffset() is None or due_at <= reviewed_at):
        raise HTTPException(422, "Approval requires a future review date with a time zone")
    audit(db, "companion.video_reviewed", video.id, user=user, decision=data.decision,
          qualification=data.qualification.strip(), review_due_at=due_at.isoformat() if due_at else None)
    if data.decision != "retired":
        video.reviewer_id = user.id
        video.reviewer_qualification = data.qualification.strip()
        video.reviewed_at = reviewed_at
        video.review_due_at = due_at if data.decision == "approved" else None
    video.approval_state = data.decision
    db.commit()
    return review_record(video)
