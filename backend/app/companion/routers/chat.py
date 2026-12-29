from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import case, select, desc, text
from app.db import get_db
from app.workflow import get_incident
from app.models import (
    ClinicalVideo,
    Incident,
    EmergencyAssistanceSession,
    EmergencyConversationMessage,
    EmergencyAssistanceAction,
    now,
)
from app.security import limited
from ..publication import requires_clinical_publication
from ..ai_service import AICompanionService
from ..case_intake import assess_case
from ..guidance import educational_video, guidance_for
from .media import approved_videos, published_video
from ..schemas import (
    StartCompanionRequest,
    CompanionChatRequest,
    ToggleActionRequest,
)

router = APIRouter(prefix="/companion")


class AssistanceRequest(BaseModel):
    incident_id: str | None = None
    tracking_code: str | None = None
    message: str | None = Field(default=None, max_length=3000)
    language: Literal["en", "te", "hi", "ta", "kn", "ml"] = "en"


def session_messages(db, session):
    return db.scalars(select(EmergencyConversationMessage).where(
        EmergencyConversationMessage.session_id == session.id,
    ).order_by(EmergencyConversationMessage.created_at, EmergencyConversationMessage.id)).all()


def session_view(db, session, incident, state, message, question):
    facts = state["facts"]
    category = facts["category"]
    topic = state.get("guidance_topic", "general")
    group = state.get("patient_group", "unknown")
    if topic == "general" and state.get("mode") != "learning" and category in ("road_collision", "fire"):
        topic = category
    video = None
    if topic != "general" or state.get("mode") != "learning":
        slug = (category if topic == "general" else topic).replace("_", "-")
        slugs = (slug,)
        if topic in ("cpr", "choking"):
            slugs = (f"{slug}-{group}",) if group != "unknown" else ()
            if group == "adult" and topic == "cpr":
                slugs += ("cpr",)
        if slugs:
            video = db.scalar(approved_videos().where(
                ClinicalVideo.language.in_((session.selected_language, "en")),
                ClinicalVideo.slug.in_(slugs),
            ).order_by(
                case((ClinicalVideo.language == session.selected_language, 0), else_=1),
                case((ClinicalVideo.slug == slugs[0], 0), else_=1),
                ClinicalVideo.version.desc(),
            ).limit(1))
    guidance = guidance_for(topic, group) if topic != "general" or state.get("mode") != "learning" else None
    if topic in ("cpr", "choking") and group == "unknown":
        guidance = None
    return {
        "session_id": session.id,
        "incident": {"case_id": incident.case_id, "category": category, "address": incident.address},
        "case_details": {key: facts.get(key) for key in ("location", "assistance_needed", "hazards")},
        "language": session.selected_language,
        "status": session.status,
        "urgency": {"critical": "CRITICAL", "high": "HIGH", "medium": "MEDIUM", "low": "LOW"}.get(incident.priority),
        "message": message,
        "follow_up_question": question,
        "actions": [],
        "video": published_video(video) if video else educational_video(topic, group),
        "guidance": guidance if guidance and guidance["source_url"] else None,
    }


@router.post("/start")
async def start_or_resume_companion(data: StartCompanionRequest, request: Request, db: Session = Depends(get_db)):
    from app.security import current
    from app.workflow import tracked

    if data.tracking_code:
        incident = tracked(db, data.tracking_code, lock=True)
        if data.incident_id and incident.id != data.incident_id:
            raise HTTPException(404, "Incident not found")
    elif data.incident_id:
        incident = get_incident(db, data.incident_id, current(request, db))
    else:
        raise HTTPException(400, "Launch AI Companion from a submitted emergency report")

    session = db.scalar(select(EmergencyAssistanceSession).where(
        EmergencyAssistanceSession.incident_id == incident.id,
        EmergencyAssistanceSession.channel == "web_voice",
    ).order_by(desc(EmergencyAssistanceSession.created_at)).limit(1).with_for_update())
    resumed = session is not None
    if not session:
        session = EmergencyAssistanceSession(
            incident_id=incident.id, channel="web_voice", status="guidance_active",
            selected_language=data.language, current_step_number=0,
        )
        db.add(session)
        db.flush()
    session.selected_language = data.language
    records = session_messages(db, session)
    previous = (session.context_json or {}).get("case_intake")
    state, message, question = await assess_case(
        incident, data.language, previous, [m.content for m in records if m.speaker == "citizen"][-8:],
    )
    state.setdefault("first_step", session.current_step_number + 1)
    session.context_json = {"case_intake": state}
    view = session_view(db, session, incident, state, message, question)
    view.update(resumed=resumed, messages=[
        {"id": m.id, "speaker": m.speaker, "language": m.language, "content": m.content}
        for m in records
        if m.speaker in ("citizen", "operator")
        or (m.speaker == "ai" and m.step_number is not None and m.step_number >= state["first_step"])
    ])
    db.commit()
    return view


@router.post("/chat")
async def companion_chat(data: CompanionChatRequest, request: Request, db: Session = Depends(get_db)):
    limited("companion-chat:" + (request.client.host if request.client else "unknown"), 120, 3600)
    session = db.scalar(select(EmergencyAssistanceSession).where(
        EmergencyAssistanceSession.id == data.session_id,
        EmergencyAssistanceSession.channel == "web_voice",
    ).with_for_update())
    if not session:
        raise HTTPException(404, "Emergency assistance session not found")
    update = data.message.strip()
    if not update:
        raise HTTPException(422, "Enter an update or answer")
    incident = db.get(Incident, session.incident_id)
    if not incident:
        raise HTTPException(404, "Incident not found")
    language = data.language or session.selected_language or "en"
    session.selected_language = language
    history = db.scalars(select(EmergencyConversationMessage.content).where(
        EmergencyConversationMessage.session_id == session.id,
        EmergencyConversationMessage.speaker == "citizen",
    ).order_by(desc(EmergencyConversationMessage.created_at)).limit(8)).all()
    previous = (session.context_json or {}).get("case_intake")
    state, message, question = await assess_case(incident, language, previous, list(reversed(history)), update)
    session.current_step_number += 1
    state.setdefault("first_step", session.current_step_number)
    session.context_json = {"case_intake": state}
    db.add_all([
        EmergencyConversationMessage(session_id=session.id, speaker=speaker, language=language,
                                     content=content, step_number=session.current_step_number)
        for speaker, content in (("citizen", update), ("ai", message))
    ])
    view = session_view(db, session, incident, state, message, question)
    db.commit()
    speech = await AICompanionService.synthesize_speech(f"{message} {question}".strip(), language=language)
    return {**view, "audio_base64": speech.get("audio_base64")}


@router.post("/actions/toggle")
def toggle_action_completed(
    data: ToggleActionRequest,
    db: Session = Depends(get_db),
):
    """Toggles completion status for an emergency action checklist item."""
    session = db.get(EmergencyAssistanceSession, data.session_id)
    if not session:
        return {"status": "ok", "completed": data.completed}

    action = db.scalar(
        select(EmergencyAssistanceAction).where(
            EmergencyAssistanceAction.session_id == session.id,
            EmergencyAssistanceAction.step_number == data.step_number,
        )
    )
    if action:
        action.status = "completed_by_citizen" if data.completed else "delivered"
        action.responded_at = now()
        db.commit()
        return {"status": "updated", "step_number": data.step_number, "completed": data.completed}

    return {"status": "not_found", "step_number": data.step_number}


@router.post("/assist")
async def persistent_assistance(data: AssistanceRequest, request: Request, db: Session = Depends(get_db)):
    from app.security import current
    from app.workflow import tracked, record
    from app.speech.intelligence import extract_context
    from ..guidance import guidance_for, CALL
    limited("assistance:" + (request.client.host if request.client else "unknown"), 120, 3600)
    if data.tracking_code:
        incident = tracked(db, data.tracking_code)
        if data.incident_id and incident.id != data.incident_id:
            raise HTTPException(404, "Incident not found")
    else:
        user = current(request, db)
        if user.role == "citizen":
            raise HTTPException(403, "Use the private tracking code for this report")
        incident = get_incident(db, data.incident_id or "", user)

    locked = True
    if db.bind and db.bind.dialect.name == "postgresql":
        locked = db.scalar(text("SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": "companion:" + incident.id})
    if not locked:
        raise HTTPException(409, "Another update is being saved. Please retry shortly.")
    session = db.scalar(select(EmergencyAssistanceSession).where(
        EmergencyAssistanceSession.incident_id == incident.id,
        EmergencyAssistanceSession.channel == "web_text").order_by(desc(EmergencyAssistanceSession.created_at)))
    if not session:
        session = EmergencyAssistanceSession(incident_id=incident.id, channel="web_text", selected_language=data.language,
            status="guidance_active", context_json={"guidance": guidance_for()})
        db.add(session)
        db.flush()
        db.add(EmergencyConversationMessage(session_id=session.id, speaker="ai", language="en", content=CALL))
    if data.message and data.message.strip():
        session.selected_language = data.language
        history = db.scalars(select(EmergencyConversationMessage).where(
            EmergencyConversationMessage.session_id == session.id,
            EmergencyConversationMessage.speaker == "citizen").order_by(desc(EmergencyConversationMessage.created_at)).limit(30)).all()
        context = incident.description + "\nLocation: " + incident.address + "\n" + "\n".join(m.content for m in reversed(history)) + "\n" + data.message
        extraction = await extract_context(context, data.language)
        guidance = guidance_for(extraction.guidance_topic, extraction.patient_group)
        reply = "\n".join(extraction.follow_up_questions) or "Your update is saved with this case. Review the source-based guidance below and follow the emergency dispatcher."
        db.add(EmergencyConversationMessage(session_id=session.id, speaker="citizen", language=data.language, content=data.message))
        db.add(EmergencyConversationMessage(session_id=session.id, speaker="ai", language=data.language, content=reply))
        if guidance["source_url"]:
            db.add(EmergencyConversationMessage(session_id=session.id, speaker="system", language="en", content="\n".join(guidance["steps"]) + "\nSource: " + guidance["source_url"]))
        session.context_json = {"extraction": extraction.model_dump(), "guidance": guidance}
        record(db, "incident.citizen_update", incident, summary=extraction.description,
            assistance_needed=extraction.assistance_needed, recommended_priority=extraction.severity)
    elif not session.context_json.get("extraction"):
        from app.models import IncidentExtraction
        saved = db.scalar(select(IncidentExtraction).where(IncidentExtraction.incident_id == incident.id))
        facts = saved.extracted_json if saved else {}
        session.context_json = {"extraction": facts, "guidance": guidance_for(facts.get("guidance_topic", "general"), facts.get("patient_group", "unknown"))}
    db.commit()
    messages = db.scalars(select(EmergencyConversationMessage).where(EmergencyConversationMessage.session_id == session.id).order_by(EmergencyConversationMessage.created_at)).all()
    context = dict(session.context_json or {})
    if requires_clinical_publication():
        context["guidance"] = guidance_for()
        messages = [message for message in messages if message.speaker == "citizen" or message.content == CALL]
    return {"session_id": session.id, "case_id": incident.case_id, "status": incident.status,
        **context, "messages": [{"id": m.id, "speaker": m.speaker, "content": m.content} for m in messages]}


@router.get("/guidance/{topic}")
def source_guidance(topic: str, patient_group: str = "unknown"):
    from ..guidance import guidance_for
    return guidance_for(topic, patient_group)
