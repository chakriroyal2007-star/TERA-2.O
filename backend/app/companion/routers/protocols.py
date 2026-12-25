from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from sqlalchemy import select, desc
from app.db import get_db
from app.models import (
    EmergencyProtocol,
    EmergencyProtocolVersion,
    EmergencyProtocolStep,
    EmergencyProtocolTranslation,
    EmergencyProtocolReview,
    now,
)
from app.security import roles, audit
from ..publication import published_versions
from ..schemas import ProtocolReviewRequest

router = APIRouter(prefix="/companion")


@router.get("/protocols")
def list_protocols(db: Session = Depends(get_db)):
    """Lists protocols with an approved version still within its review window."""
    available = published_versions().where(EmergencyProtocolVersion.protocol_id == EmergencyProtocol.id)
    protocols = db.scalars(select(EmergencyProtocol).where(
        EmergencyProtocol.status == "approved", available.exists(),
    ).order_by(EmergencyProtocol.category)).all()
    return [
        {
            "id": p.id,
            "category": p.category,
            "subtype": p.subtype,
            "title": p.title,
            "summary": p.summary,
            "status": p.status,
            "patient_group": p.applicable_patient_group,
        }
        for p in protocols
    ]


@router.get("/protocols/{id}")
def get_protocol_detail(id: str, db: Session = Depends(get_db)):
    """Retrieves full protocol details, steps, and translations."""
    protocol = db.get(EmergencyProtocol, id)
    if not protocol or protocol.status != "approved":
        raise HTTPException(404, "Protocol not found")

    ver = db.scalar(published_versions().where(
        EmergencyProtocolVersion.protocol_id == protocol.id
    ).order_by(desc(EmergencyProtocolVersion.version_number)).limit(1))
    if not ver:
        raise HTTPException(404, "Protocol not found")
    steps = []
    if ver:
        steps_raw = db.scalars(
            select(EmergencyProtocolStep).where(
                EmergencyProtocolStep.version_id == ver.id
            ).order_by(EmergencyProtocolStep.step_number)
        ).all()
        for s in steps_raw:
            translations = db.scalars(
                select(EmergencyProtocolTranslation).where(
                    EmergencyProtocolTranslation.step_id == s.id,
                    EmergencyProtocolTranslation.version_id == ver.id,
                    EmergencyProtocolTranslation.medical_review_verified.is_(True),
                )
            ).all()
            steps.append({
                "step_number": s.step_number,
                "title": s.instruction_title,
                "text": s.instruction_text,
                "warning": s.danger_warning,
                "escalation": s.escalation_trigger,
                "translations": {t.language: t.translated_instruction for t in translations},
            })

    return {
        "id": protocol.id,
        "category": protocol.category,
        "subtype": protocol.subtype,
        "title": protocol.title,
        "summary": protocol.summary,
        "status": protocol.status,
        "recognition_criteria": protocol.recognition_criteria,
        "contraindications": protocol.contraindications,
        "version": ver.version_number if ver else 1,
        "approval_status": ver.medical_approval_status if ver else "draft",
        "steps": steps,
    }


@router.post("/protocols/{id}/review")
def review_protocol(
    id: str,
    data: ProtocolReviewRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(roles("admin")),
):
    """Medical reviewer approves, rejects, or requests changes on a protocol."""
    protocol = db.get(EmergencyProtocol, id)
    if not protocol:
        raise HTTPException(404, "Protocol not found")

    ver = db.scalar(
        select(EmergencyProtocolVersion).where(
            EmergencyProtocolVersion.protocol_id == protocol.id
        ).order_by(desc(EmergencyProtocolVersion.version_number))
    )
    if not ver:
        raise HTTPException(404, "Protocol version not found")

    reviewed_at = now()
    if data.review_due_date and data.review_due_date <= reviewed_at:
        raise HTTPException(422, "The next review date must be in the future")
    rights = (data.offline_rights_reference or "").strip()
    if data.offline_rights_reference is not None and (
        len(rights) < 3 or data.decision != "approved" or not data.review_due_date
    ):
        raise HTTPException(422, "Offline distribution requires a rights reference, approval and a future review date")

    review = EmergencyProtocolReview(
        version_id=ver.id,
        reviewer_id=user.id,
        reviewer_medical_qualification=data.reviewer_medical_qualification,
        decision=data.decision,
        comments=data.comments,
    )
    db.add(review)

    if data.decision == "approved":
        ver.medical_approval_status = "approved"
        ver.approved_by_id = user.id
        ver.approved_at = reviewed_at
        if data.review_due_date is not None:
            ver.review_due_date = data.review_due_date
        ver.offline_rights_reference = rights or None
        protocol.status = "approved"
    elif data.decision == "rejected":
        ver.medical_approval_status = "rejected"
        protocol.status = "draft"

    audit(db, "companion.protocol_reviewed", protocol.id, user=user, decision=data.decision, reviewer=user.name, offline_distribution=bool(rights))
    db.commit()

    return {
        "status": "review_recorded",
        "decision": data.decision,
        "protocol_id": protocol.id,
        "protocol_status": protocol.status,
    }
