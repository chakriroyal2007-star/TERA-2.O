import secrets, math, json, asyncio
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, UUID4, model_validator
from sqlalchemy import select, func, or_, and_, text, case, event as sqlalchemy_event
from sqlalchemy.orm import aliased
from .responder_inbox import enqueue_mission_notification
from .responder_shifts import check_shift_assignment, dispatch_candidate_crews
from .config import settings, uses_public_intake_gate
from .capacity_freshness import capacity_snapshot
from .db import SessionLocal, get_db
from .models import (
    Incident,
    PilotServiceArea,
    PilotOperatingApproval,
    PilotReceivingHospital,
    Organization,
    Membership,
    Session,
    OperatorDeskDuty,
    Report,
    ReporterMeetingLocation,
    TrackingShare,
    DispatchTrackingUpdate,
    CitizenEmergencyProfile,
    IncidentContactShare,
    Event,
    User,
    Ambulance,
    Mission,
    MissionUpdateReceipt,
    Hospital,
    Department,
    Capacity,
    CapacityHistory,
    Patient,
    Referral,
    Reservation,
    Transcript,
    IncidentExtraction,
    Evidence,
    IncidentStatusHistory,
    PoliceHandoff,
    ETAPredictionRecord,
    now,
    tracking_expiry,
)
from .security import current, roles, scope, digest, limited, audit
from .captcha import verify_captcha_token
from .routing.service import RoutingService

router = APIRouter(tags=["Emergency workflow"])
OPS = ("operator", "admin")
EXTERNAL_HANDOFF_EVENT = "dispatch.external_response"
DISPATCH_TERMINAL_STATES = ("closed", "resolved", "rejected", "duplicate")
STAFF = ("operator", "admin", "hospital", "responder", "analyst")
IncidentCategory = Literal["medical", "road_collision", "fire", "disaster", "other"]


def generate_case_id(db):
    prefix = f"TERA-{now().year}-"
    if db.get_bind().dialect.name == "postgresql":
        return prefix + str(db.scalar(text("SELECT nextval('incident_case_number')")))
    return prefix + secrets.token_hex(8)


class Location(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def paired(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Supply both coordinates or neither")
        return self


class MeetingLocation(Location):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    landmark: str = Field(default="", max_length=240)
    entrance: str | None = Field(default=None, min_length=3, max_length=240)

    @model_validator(mode="after")
    def validate_location(self):
        if self.latitude is None and len(self.landmark) < 3 and not self.entrance:
            raise ValueError("Enter a landmark or provide a GPS position")
        return self


class MeetingLocationUpdate(MeetingLocation):
    request_key: UUID


def meeting_location_fields(location):
    fields = location.model_dump(exclude={"request_key"})
    if location.entrance:
        point = next((p for p in settings().campus_access_points
                      if f"{p.name} · {p.ambulance_entrance}" == location.entrance), None)
        if not point:
            raise HTTPException(422, "Select an available crew entrance")
        fields.update(entrance_latitude=point.latitude, entrance_longitude=point.longitude)
    return fields


def latest_meeting_location(db, incident_id):
    row = db.scalar(select(ReporterMeetingLocation).where(
        ReporterMeetingLocation.incident_id == incident_id,
    ).order_by(ReporterMeetingLocation.created_at.desc(), ReporterMeetingLocation.id.desc()).limit(1))
    return {field: getattr(row, field) for field in (
        "landmark", "latitude", "longitude", "entrance", "entrance_latitude", "entrance_longitude", "created_at",
    )} if row else None


class IncidentCreate(Location):
    model_config = ConfigDict(str_strip_whitespace=True)
    category: IncidentCategory
    reporting_for: Literal["self", "nearby", "elsewhere"] | None = None
    description: str = Field(min_length=10, max_length=5000)
    address: str = Field(min_length=3, max_length=500)
    casualties_count: int | None = Field(default=None, ge=0, le=100000)
    injuries_description: str | None = None
    severity: Literal["low", "medium", "high", "critical"] | None = None
    detected_language: str | None = None
    english_translation: str | None = None
    vehicles_involved: str | None = None
    immediate_hazards: str | None = None
    requested_assistance: str | None = None
    citizen_contact: str | None = None
    reporter_meeting_location: MeetingLocation | None = None
    recording_id: str | None = None
    corrected_transcript: str | None = Field(default=None, max_length=10000)
    expected_transcript_revision: int | None = Field(default=None, ge=0)
    guided_text_source: Literal["typed", "browser_speech"] | None = None
    guided_source_text: str | None = Field(default=None, min_length=1, max_length=10000)
    confirmed_extraction: dict = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    idempotency_key: str | None = Field(default=None, min_length=16, max_length=64)
    hospital_id: str | None = None
    captcha_token: str | None = None

    @model_validator(mode="after")
    def guided_text_pair(self):
        if bool(self.guided_text_source) != bool(self.guided_source_text):
            raise ValueError("Provide both the guided text source and its text")
        if self.recording_id and self.guided_text_source:
            raise ValueError("A guided text source cannot be attached as a recording")
        return self



class Note(BaseModel):
    text: str = Field(min_length=3, max_length=3000)


class Verify(BaseModel):
    priority: Literal["low", "medium", "high", "critical"]
    note: str = Field(min_length=3, max_length=1000)
    casualties_count: int | None = Field(default=None, ge=0, le=100000)


class Dispatch(BaseModel):
    ambulance_id: str
    responder_id: str
    origin_lat: float | None = None
    origin_lng: float | None = None
    override_reason: str | None = None
    patient_ids: list[str] = Field(default_factory=list, max_length=100)


class Progress(BaseModel):
    status: Literal["acknowledged", "en_route", "on_scene", "transporting", "handover", "completed"]
    note: str = Field(default="", max_length=1000)
    expected_status: Literal["assigned", "acknowledged", "en_route", "on_scene", "transporting", "handover"] | None = None
    client_update_id: UUID | None = None

    @model_validator(mode="after")
    def allowed_offline_update(self):
        if self.client_update_id and (
            self.status not in ("acknowledged", "en_route", "on_scene")
            or self.expected_status is None or self.note
        ):
            raise ValueError("Queued updates require an expected status and permit only acceptance, travel or arrival without notes")
        return self


class ReferralCreate(BaseModel):
    capacity_id: str
    patient_id: str | None = None
    patient_name: str | None = None
    priority: str | None = "immediate"
    eta_minutes: int | None = Field(default=None, ge=0, le=10080)
    notes: str | None = None


class Decision(BaseModel):
    accept: bool
    reason: str = Field(min_length=3, max_length=1000)


class CapacityUpdate(BaseModel):
    total: int = Field(ge=0, le=100000)
    occupied: int = Field(ge=0, le=100000)
    out_of_service: int = Field(default=0, ge=0, le=100000)
    reason: str = Field(default="Capacity adjustment", min_length=3, max_length=255)


class OnboardingCapacity(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    kind: str = Field(default="Emergency Bed", min_length=1, max_length=24)
    department: str | None = None
    total: int = Field(default=0, ge=0, le=100000)
    occupied: int = Field(default=0, ge=0, le=100000)
    out_of_service: int = Field(default=0, ge=0, le=100000)


class HospitalOnboard(BaseModel):
    name: str = Field(min_length=3, max_length=160)
    hospital_type: str = Field(default="General Hospital")
    reg_identifier: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str = Field(min_length=3, max_length=255)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    postal_code: str | None = None
    country: str = Field(default="India")
    latitude: float | None = None
    longitude: float | None = None
    contact_person: str | None = None
    contact_designation: str | None = None
    emergency_phone: str | None = None
    operating_status: str = Field(default="Operational")
    departments: list[dict] = Field(default_factory=list)
    capacities: list[OnboardingCapacity] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)
    auto_approve: bool = Field(default=True)


class PatientCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(default="Unidentified Patient", min_length=1, max_length=120)
    triage_priority: str = Field(default="immediate")
    age: int | None = Field(default=None, ge=0, le=130)
    gender: str | None = None
    condition_summary: str | None = None
    requested_department: str | None = None
    required_bed_category: str | None = None


class Duplicate(BaseModel):
    duplicate_of: str
    note: str = Field(min_length=3, max_length=1000)


def serial(obj):
    result = {}
    for c in obj.__table__.columns:
        if isinstance(obj, Incident) and c.name.startswith(("dispatch_owner_", "dispatch_transfer_")):
            continue
        if c.name in ("tracking_hash", "tracking_expires_at", "tracking_owner_id", "password_hash", "google_subject", "mfa_secret", "mfa_last_step"):
            continue
        val = getattr(obj, c.name)
        if isinstance(val, datetime):
            if val.tzinfo is None:
                val = val.replace(tzinfo=timezone.utc)
            val = val.isoformat()
        result[c.name] = val
    if isinstance(obj, User):
        result.update(role=obj.role, organization_id=obj.organization_id)
    return result


def record(db, event_kind, incident=None, user=None, event_scope=None, **payload):
    # Serialize event ID allocation through commit on Postgres; safe no-op on SQLite
    try:
        if db.bind and db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(84637201)"))
    except Exception:
        pass
    db.add(
        Event(
            kind=event_kind,
            incident_id=incident.id if incident else None,
            organization_id=event_scope
            if event_scope is not None
            else (incident.organization_id if incident else (user.organization_id if user else None)),
            actor_id=user.id if user else None,
            payload=payload,
        )
    )
    audit(db, event_kind, incident.id if incident else payload.get("id", ""), user, **payload)
    db.info["dispatch_events_pending"] = True


@sqlalchemy_event.listens_for(SessionLocal, "after_commit")
def publish_committed_events(db):
    if db.in_nested_transaction() or not db.info.pop("dispatch_events_pending", False):
        return
    from .telemetry import publish_realtime_event
    publish_realtime_event("channel:events", {"kind": "events_committed"})


@sqlalchemy_event.listens_for(SessionLocal, "after_soft_rollback")
def discard_rolled_back_events(db, transaction):
    if transaction.parent is None:
        db.info.pop("dispatch_events_pending", None)


def hospital_scope(user, hospital_id=None):
    query = select(Hospital.id).where(Hospital.organization_id == user.organization_id)
    if user.hospital_id:
        query = query.where(Hospital.id == user.hospital_id)
    if hospital_id:
        query = query.where(Hospital.id == hospital_id)
    return query


def scoped_referrals(query, user, hospital_id=None):
    if user.role == "hospital":
        return query.join(Capacity).join(Department).where(
            Department.hospital_id.in_(hospital_scope(user, hospital_id)),
        )
    if user.role == "responder":
        assigned = select(Patient.id).join(Mission, Patient.mission_id == Mission.id).where(
            Mission.responder_id == user.id,
        )
        # An incident-level referral has no patient link. Only assign it to a
        # crew while it has the sole active mission for that incident.
        other = aliased(Mission)
        legacy_incidents = select(Mission.incident_id).where(
            Mission.responder_id == user.id,
            Mission.status.not_in(("completed", "cancelled")),
            ~select(other.id).where(
                other.incident_id == Mission.incident_id,
                other.id != Mission.id,
                other.status.not_in(("completed", "cancelled")),
            ).exists(),
        )
        return query.where(or_(
            Referral.patient_id.in_(assigned),
            and_(Referral.patient_id.is_(None), Referral.incident_id.in_(legacy_incidents)),
        ))
    return query


def scoped_patients(incident_id, user):
    query = select(Patient)
    if incident_id is not None:
        query = query.where(Patient.incident_id == incident_id)
    if user.role == "responder":
        query = query.join(Mission, Patient.mission_id == Mission.id).where(Mission.responder_id == user.id)
    elif user.role == "hospital":
        referred = scoped_referrals(select(Referral.patient_id), user)
        query = query.where(Patient.id.in_(referred))
    return query.order_by(Patient.created_at, Patient.id)


def scope_staff_events(query, user):
    if user.role not in OPS:
        query = query.where(~Event.kind.startswith("dispatch.ownership_", autoescape=True), Event.kind != EXTERNAL_HANDOFF_EVENT)
    if user.role not in ("hospital", "responder"):
        return query
    patient_ids = scoped_patients(None, user).with_only_columns(Patient.id).order_by(None)
    referral_ids = scoped_referrals(select(Referral.id), user)
    if user.role == "responder":
        mission_ids = select(Mission.id).where(Mission.responder_id == user.id)
    else:
        current_referrals = scoped_referrals(select(Referral.patient_id).where(
            Referral.status.in_(("pending", "accepted", "arrived")),
        ), user)
        mission_ids = select(Patient.mission_id).where(
            Patient.id.in_(current_referrals), Patient.mission_id.is_not(None),
        )
    assigned_mission = Event.payload["mission_id"].as_string()
    patient = Event.payload["patient_id"].as_string()
    referral = Event.payload["referral_id"].as_string()
    return query.where(
        or_(patient.is_(None), patient.in_(patient_ids)),
        or_(referral.is_(None), referral.in_(referral_ids)),
        or_(assigned_mission.is_(None), assigned_mission.in_(mission_ids)),
    )


def incident_events(db, incident_id, user):
    query = select(Event).where(Event.incident_id == incident_id)
    return db.scalars(scope_staff_events(query, user).order_by(Event.id)).all()


def get_incident(db, id, user=None, lock=False):
    norm = id.strip()
    q = select(Incident).where(
        or_(
            Incident.id == norm,
            Incident.case_id == norm.upper(),
        )
    )
    i = db.scalar(q.with_for_update().execution_options(populate_existing=True) if lock else q)
    if not i:
        raise HTTPException(404, "Incident not found")
    if user and i.organization_id is None and user.role in OPS:
        return i
    if user and user.role == "responder":
        if not db.scalar(select(Mission.id).where(Mission.incident_id == i.id, Mission.responder_id == user.id)):
            raise HTTPException(404, "Incident not found")
    elif user and user.role == "hospital":
        found = db.scalar(scoped_referrals(
            select(Referral.id).where(Referral.incident_id == i.id), user,
        ).limit(1))
        if not found:
            raise HTTPException(404, "Incident not found")
    elif user:
        scope(user, i.organization_id)
    return i


def active_tracking_incident(db, code: str, lock: bool = False):
    query = select(Incident).where(
        Incident.tracking_hash == digest(code.strip()),
        Incident.tracking_expires_at > now(),
    )
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return db.scalar(query)


def tracked(db, code: str, lock: bool = False):
    incident = active_tracking_incident(db, code, lock)
    if not incident:
        raise HTTPException(404, "Tracking code not found")
    return incident


def submission_tracking_code(incident: Incident, idempotency_key: str):
    code = "TRK-" + digest("tracking:" + idempotency_key)
    if digest(code) != incident.tracking_hash or incident.tracking_expires_at <= now():
        raise HTTPException(409, "This report was already received and its original tracking code is no longer active")
    return code


class TrackingRotation(BaseModel):
    request_key: UUID


@router.post("/public/track/{code}/rotate")
def rotate_tracking(code: str, data: TrackingRotation, request: Request, response: Response, db=Depends(get_db)):
    limited("tracking-rotate:" + (request.client.host if request.client else "unknown"), 20, 3600)
    response.headers["Cache-Control"] = "no-store"
    replacement = "TRK-" + digest(f"tracking-rotation:{code.strip()}:{data.request_key}")
    incident = active_tracking_incident(db, code, lock=True)
    if not incident:
        previous_rotation = tracked(db, replacement)
        return {"tracking_code": replacement, "expires_at": previous_rotation.tracking_expires_at}
    incident.tracking_hash = digest(replacement)
    incident.tracking_expires_at = tracking_expiry()
    record(db, "tracking.code_replaced", incident)
    expires_at = incident.tracking_expires_at
    db.commit()
    return {"tracking_code": replacement, "expires_at": expires_at}


def verified_tracking_account(user=Depends(current)):
    if not user.verified:
        raise HTTPException(403, "Verify your account email before using tracking recovery")
    return user


@router.post("/public/track/{code}/save-to-account")
def save_tracking_to_account(
    code: str, request: Request, response: Response, user=Depends(verified_tracking_account), db=Depends(get_db),
):
    limited("tracking-save:" + user.id, 20, 3600)
    response.headers["Cache-Control"] = "no-store"
    incident = tracked(db, code, lock=True)
    if incident.tracking_owner_id and incident.tracking_owner_id != user.id:
        raise HTTPException(409, "This case is already saved to an account")
    if incident.tracking_owner_id is None:
        incident.tracking_owner_id = user.id
        record(db, "tracking.recovery_enabled", incident, user)
        db.commit()
    return {"status": "saved", "case_id": incident.case_id}


@router.get("/account/tracking")
def saved_tracking_cases(response: Response, user=Depends(verified_tracking_account), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    limited("tracking-account-list:" + user.id, 60, 60)
    cases = db.execute(select(Incident.case_id, Incident.status, Incident.created_at).where(
        Incident.tracking_owner_id == user.id,
    ).order_by(Incident.created_at.desc(), Incident.id.desc()).limit(50))
    return [{"case_id": case_id, "status": status, "created_at": created_at} for case_id, status, created_at in cases]


CONTACT_SHARING_TERMINAL_STATES = ("closed", "resolved", "duplicate", "rejected")


def owned_contact_case(db, case_id: str, user, lock: bool = False):
    if user.role != "citizen":
        raise HTTPException(403, "A verified citizen account is required")
    query = select(Incident).where(Incident.case_id == case_id.upper(), Incident.tracking_owner_id == user.id)
    incident = db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if not incident:
        raise HTTPException(404, "No saved case matches this reference")
    return incident


def incident_contact_share_data(db, incident_id: str):
    share = db.get(IncidentContactShare, incident_id)
    return {"contacts": share.contacts, "shared_at": share.shared_at} if share else None


@router.get("/account/tracking/{case_id}/emergency-contacts")
def get_case_emergency_contacts(case_id: str, response: Response, user=Depends(verified_tracking_account), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    incident = owned_contact_case(db, case_id, user)
    profile = db.get(CitizenEmergencyProfile, user.id)
    return {
        "available": profile.contacts if profile else [],
        "shared": incident_contact_share_data(db, incident.id),
        "can_share": incident.status not in CONTACT_SHARING_TERMINAL_STATES,
    }


class CaseContactsSelection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    contacts: list[tuple[str, str]] = Field(min_length=1, max_length=5)
    consent_to_share: Literal[True]


@router.put("/account/tracking/{case_id}/emergency-contacts")
def share_case_emergency_contacts(
    case_id: str, data: CaseContactsSelection, response: Response, user=Depends(verified_tracking_account), db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    incident = owned_contact_case(db, case_id, user, lock=True)
    if incident.status in CONTACT_SHARING_TERMINAL_STATES:
        raise HTTPException(409, "This case no longer accepts shared contacts")
    profile = db.get(CitizenEmergencyProfile, user.id)
    available = {(item["name"], item["phone"]): item for item in profile.contacts} if profile else {}
    selection = list(dict.fromkeys(data.contacts))
    if any(contact not in available for contact in selection):
        raise HTTPException(409, "A selected contact has changed. Refresh your contacts and try again.")
    contacts = [available[contact] for contact in selection]
    share = db.get(IncidentContactShare, incident.id)
    if not share or share.contacts != contacts:
        if not share:
            share = IncidentContactShare(incident_id=incident.id)
            db.add(share)
        share.contacts = contacts
        share.shared_at = now()
        record(db, "tracking.emergency_contacts_shared", incident, user)
        db.commit()
    return {"contacts": share.contacts, "shared_at": share.shared_at}


@router.delete("/account/tracking/{case_id}/emergency-contacts")
def revoke_case_emergency_contacts(case_id: str, response: Response, user=Depends(verified_tracking_account), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    incident = owned_contact_case(db, case_id, user, lock=True)
    share = db.get(IncidentContactShare, incident.id)
    if share:
        db.delete(share)
        record(db, "tracking.emergency_contacts_revoked", incident, user)
        db.commit()
    return {"shared": None}


class TrackingRecovery(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    case_id: str = Field(min_length=3, max_length=32)


@router.post("/account/tracking/recover")
def recover_tracking(
    data: TrackingRecovery, response: Response, user=Depends(verified_tracking_account), db=Depends(get_db),
):
    limited("tracking-recover:" + user.id, 15, 3600)
    response.headers["Cache-Control"] = "no-store"
    incident = db.scalar(select(Incident).where(
        Incident.case_id == data.case_id.upper(), Incident.tracking_owner_id == user.id,
    ).with_for_update().execution_options(populate_existing=True))
    if not incident:
        raise HTTPException(404, "No saved case matches this reference")
    replacement = "TRK-" + secrets.token_urlsafe(32)
    incident.tracking_hash = digest(replacement)
    incident.tracking_expires_at = tracking_expiry()
    expires_at = incident.tracking_expires_at
    record(db, "tracking.code_recovered", incident, user)
    db.commit()
    return {"tracking_code": replacement, "expires_at": expires_at}


class IncidentReceiptLookup(BaseModel):
    idempotency_key: UUID4


def existing_incident_receipt(incident, key):
    code = submission_tracking_code(incident, key)
    return {
        "id": incident.id,
        "case_id": incident.case_id,
        "tracking_code": code,
        "pdf_url": f"/api/v1/public/track/{code}/report",
        "status": incident.status,
        "duplicate": True,
        "intake_coverage": incident.intake_coverage,
    }


@router.post("/public/incident-receipts")
def incident_receipt(data: IncidentReceiptLookup, request: Request, db=Depends(get_db)):
    limited("report-receipt:" + (request.client.host if request.client else "unknown"), 30, 60)
    key = str(data.idempotency_key)
    incident = db.scalar(select(Incident).where(Incident.idempotency_key == key))
    if incident is None:
        raise HTTPException(404, "TERA has no confirmed receipt for this submission")
    return existing_incident_receipt(incident, key)


@router.post("/public/incidents", status_code=201)
@router.post("/incidents", status_code=201)
async def report(data: IncidentCreate, request: Request, db=Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    limited("report:" + client_ip, 30, 3600)
    await verify_captcha_token(data.captcha_token, client_ip)

    # Idempotency check
    idem_key = data.idempotency_key or request.headers.get("Idempotency-Key") or request.headers.get("X-Idempotency-Key")
    if idem_key:
        if not 16 <= len(idem_key) <= 64:
            raise HTTPException(422, "Idempotency key must contain 16 to 64 characters")
        if db.bind and db.bind.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": idem_key})
        existing = db.scalar(select(Incident).where(Incident.idempotency_key == idem_key))
        if existing:
            return existing_incident_receipt(existing, idem_key)

    intake_coverage = public_submission_coverage(db, data.latitude, data.longitude, data.category)
    meeting_fields = meeting_location_fields(data.reporter_meeting_location) if data.reporter_meeting_location else None

    if data.hospital_id and (settings().pilot_dispatch_enforced or (uses_public_intake_gate() and intake_coverage == "outside")):
        raise HTTPException(422, "Hospital referrals require dispatch coordination")

    code = "TRK-" + (digest("tracking:" + idem_key) if idem_key else secrets.token_urlsafe(24))
    case_id = generate_case_id(db)

    i = Incident(
        case_id=case_id,
        idempotency_key=idem_key,
        tracking_hash=digest(code),
        category=data.category,
        reporting_for=data.reporting_for,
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
        hospital_id=data.hospital_id,
    )
    db.add(i)
    db.flush()

    if data.recording_id:
        from .speech.access import require_draft

        rec = require_draft(db, data.recording_id, request, lock=True)
        if rec:
            rec.incident_id = i.id
            rec.recording_status = "completed"
            ext = db.scalar(select(IncidentExtraction).where(IncidentExtraction.recording_id == rec.id))
            if ext:
                ext.incident_id = i.id
                ext.user_confirmed = True
                if data.confirmed_extraction:
                    from .speech.extraction import ExtractedIncident
                    from pydantic import ValidationError
                    try:
                        confirmed = ExtractedIncident.model_validate({**ext.extracted_json, **data.confirmed_extraction})
                    except ValidationError:
                        raise HTTPException(422, "Please check the confirmed extraction fields")
                    if (data.casualties_count is not None and confirmed.total_people is not None
                            and data.casualties_count > confirmed.total_people - (confirmed.safe_people or 0)):
                        raise HTTPException(422, "Assistance count exceeds the people not confirmed safe. Correct it or leave it unknown.")
                    ext.extracted_json = {**ext.extracted_json, **confirmed.model_dump(exclude={"source_transcript", "extraction_provider"}),
                        "affected_people": data.casualties_count, "assistance_needed": data.casualties_count}
            if data.corrected_transcript or data.expected_transcript_revision is not None:
                from .speech.corrections import check_transcript_revision, save_transcript_correction

                tr = db.scalar(select(Transcript).where(Transcript.recording_id == rec.id))
                if tr:
                    check_transcript_revision(db, tr, data.expected_transcript_revision)
                    if data.corrected_transcript:
                        save_transcript_correction(db, tr, data.corrected_transcript, source="submission")

    if data.guided_text_source:
        from .speech.extraction import ExtractedIncident
        from pydantic import ValidationError

        try:
            confirmed = ExtractedIncident.model_validate({
                "title": "Reviewed emergency report",
                **data.confirmed_extraction,
                "category": data.category,
                "description": data.description,
                "location_text": data.address,
                "affected_people": data.casualties_count,
                "assistance_needed": data.casualties_count,
                "source_transcript": data.guided_source_text,
                "detected_language": data.detected_language or "en",
                "severity": data.severity or "medium",
                "extraction_provider": "reviewed_text",
            })
        except ValidationError as exc:
            raise HTTPException(422, "Please check the confirmed extraction fields") from exc
        if (data.casualties_count is not None and confirmed.total_people is not None
                and data.casualties_count > confirmed.total_people - (confirmed.safe_people or 0)):
            raise HTTPException(422, "Assistance count exceeds the people not confirmed safe. Correct it or leave it unknown.")
        db.add(IncidentExtraction(
            incident_id=i.id, extracted_json={**confirmed.model_dump(), "intake_source": data.guided_text_source},
            extraction_status="confirmed", user_confirmed=True,
        ))

    if data.evidence_ids:
        for eid in data.evidence_ids:
            ev = db.scalar(select(Evidence).where(Evidence.id == eid).with_for_update())
            if not ev or ev.incident_id is not None:
                raise HTTPException(409, "Evidence is missing or already attached to a report")
            ev.incident_id = i.id

    db.add(Report(incident_id=i.id, text=data.description, hospital_id=data.hospital_id))
    if data.hospital_id:
        prim_cap = db.scalar(
            select(Capacity)
            .join(Department)
            .where(Department.hospital_id == data.hospital_id)
            .order_by(case((Capacity.kind == "emergency", 0), (Capacity.kind == "icu", 1), else_=2))
        )
        if prim_cap:
            ref = Referral(
                incident_id=i.id,
                capacity_id=prim_cap.id,
                status="pending",
                reason=f"Direct emergency report routed to hospital: {data.category}",
                priority="immediate" if (data.severity in ("critical", "high")) else "delayed",
                referred_at=now(),
            )
            db.add(ref)
    db.add(
        IncidentStatusHistory(
            incident_id=i.id,
            previous_status="",
            new_status=i.status,
            notes="Emergency incident reported",
        )
    )
    record(db, "incident.reported", i, case_id=case_id, category=i.category)
    if meeting_fields:
        db.add(ReporterMeetingLocation(
            incident_id=i.id, request_key=str(uuid4()), **meeting_fields,
        ))
        record(db, "reporter.meeting_location_received", i)

    try:
        from app.speech.report import generate_incident_pdf

        pdf_bytes = generate_incident_pdf(i)
        pdf_dir = Path(settings().recordings_dir) / "reports"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        pdf_file = pdf_dir / f"{case_id}.pdf"
        pdf_file.write_bytes(pdf_bytes)
        i.pdf_path = str(pdf_file)
    except Exception:
        pass

    db.commit()
    return {
        "id": i.id,
        "case_id": case_id,
        "tracking_code": code,
        "status": i.status,
        "intake_coverage": i.intake_coverage,
        "pdf_url": f"/api/v1/public/track/{code}/report",
    }


def tracking_update_view(update: DispatchTrackingUpdate):
    return {"id": update.id, "message": update.message, "created_at": update.created_at}


def published_tracking_updates(db, incident_id: str):
    updates = db.scalars(
        select(DispatchTrackingUpdate).where(DispatchTrackingUpdate.incident_id == incident_id)
        .order_by(DispatchTrackingUpdate.created_at.desc(), DispatchTrackingUpdate.id.desc()).limit(20)
    )
    return [tracking_update_view(update) for update in updates]


class PublishTrackingUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    request_key: UUID
    message: str = Field(min_length=3, max_length=1000)


@router.post("/incidents/{id}/tracking-updates", status_code=201)
def publish_tracking_update(id: str, data: PublishTrackingUpdate, user=Depends(roles(*OPS)), db=Depends(get_db)):
    incident = get_incident(db, id, user, lock=True)
    scope(user, incident.organization_id)
    request_key = str(data.request_key)
    previous = db.scalar(select(DispatchTrackingUpdate).where(
        DispatchTrackingUpdate.incident_id == incident.id,
        DispatchTrackingUpdate.request_key == request_key,
    ))
    if previous:
        if previous.message != data.message:
            raise HTTPException(409, "This publish request has already been used for another message")
        return tracking_update_view(previous)
    if incident.status in ("duplicate", "rejected"):
        raise HTTPException(409, "This incident is no longer accepting tracking updates")
    update = DispatchTrackingUpdate(incident_id=incident.id, request_key=request_key, message=data.message)
    db.add(update)
    db.flush()
    record(db, "tracking.update_published", incident, user, update_id=update.id)
    result = tracking_update_view(update)
    db.commit()
    return result


def public_hospital_coordination(db, incident: Incident):
    latest = select(
        Referral.id,
        func.row_number().over(
            partition_by=Referral.patient_id,
            order_by=(Referral.created_at.desc(), Referral.id.desc()),
        ).label("position"),
    ).where(Referral.incident_id == incident.id).subquery()
    rows = db.execute(
        select(Referral.status, Hospital.id, Hospital.name, Hospital.city, Reservation.status, Reservation.expires_at)
        .join(latest, latest.c.id == Referral.id)
        .join(Capacity, Capacity.id == Referral.capacity_id)
        .join(Department, Department.id == Capacity.department_id)
        .join(Hospital, Hospital.id == Department.hospital_id)
        .outerjoin(Reservation, Reservation.referral_id == Referral.id)
        .where(latest.c.position == 1)
        .order_by(Hospital.name, Hospital.id, Referral.status)
    )
    destinations = {}
    awaiting_response = False
    needs_confirmation = False
    active = incident.status not in ("closed", "resolved", "duplicate", "rejected")
    current_time = now()
    for status, hospital_id, name, city, reservation_status, expires_at in rows:
        reserved = reservation_status == "reserved" and (expires_at is None or expires_at > current_time)
        if status == "handed_over" or (active and status in ("accepted", "arrived") and reserved):
            destinations[hospital_id, status] = {"name": name, "city": city, "status": status}
        elif active and status == "pending":
            awaiting_response = True
        elif active:
            needs_confirmation = True
    return {
        "destinations": list(destinations.values()),
        "awaiting_response": awaiting_response,
        "needs_confirmation": needs_confirmation,
    }


PUBLIC_TRACKING_MILESTONES = {
    "incident.reported": "Report received",
    "incident.voice_reported": "Voice report received",
    "incident.verified": "Operator verified the report",
    "incident.acknowledged": "Operator acknowledged",
    "mission.assigned": "Crew assigned",
    "mission.acknowledged": "Crew accepted",
    "mission.en_route": "Crew travelling to the scene",
    "mission.on_scene": "Crew arrived at the scene",
    "mission.transporting": "Patient transport started",
    "mission.handover": "Crew began hospital handover",
    "mission.completed": "Crew completed the mission",
    "mission.cancelled": "Crew assignment cancelled",
    "mission.reassigned": "A replacement crew was assigned",
    "referral.accepted": "Hospital accepted the referral",
    "referral.arrived": "Hospital recorded arrival",
    "referral.handed_over": "Hospital confirmed handover",
    "incident.closed": "Incident closed",
    "incident.resolved": "Incident resolved",
    "incident.duplicate": "Report marked as duplicate",
    "incident.cancellation_requested": "Cancellation requested",
    "incident.cancellation_accepted": "Dispatch accepted cancellation",
    "incident.cancellation_declined": "Dispatch kept the report open",
}


def public_tracking_milestones(db, incident_id: str):
    return db.execute(select(Event.kind, Event.created_at).where(
        Event.incident_id == incident_id,
        Event.kind.in_(PUBLIC_TRACKING_MILESTONES),
    ).order_by(Event.id)).all()


@router.get("/public/track/{code}")
def track(code: str, request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    client_ip = request.client.host if request.client else "unknown"
    limited("tracking:" + client_ip, 60, 60)
    i = tracked(db, code)
    def format_ts(dt):
        if not dt:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat()

    from .routing.live_eta import ROAD_PROVIDERS, recent_live_route
    from .telemetry import STALE_TELEMETRY_THRESHOLD_SECONDS, location_age_seconds

    active_mission = db.scalar(
        select(Mission)
        .where(Mission.incident_id == i.id, Mission.status.in_(("en_route", "on_scene", "transporting", "handover")))
        .order_by(case((Mission.status == "en_route", 0), else_=1), Mission.created_at.desc(), Mission.id.desc())
        .limit(1)
    )
    eta_label = None
    eta_source = None
    route_polyline = []
    eta_seconds = None
    distance_meters = None
    responder_info = None
    ambulance_loc = None
    if active_mission:
        amb = db.get(Ambulance, active_mission.ambulance_id)
        resp = db.get(User, active_mission.responder_id)
        responder_info = {
            "driver_name": (amb.driver_name if amb else None) or (resp.name if resp else None),
            "driver_phone": (amb.driver_phone if amb else None) or (resp.phone if resp else None),
            "ambulance_registration": amb.registration if amb else None,
            "vehicle_type": amb.vehicle_type if amb else None,
        }

        loc_dt = active_mission.location_at
        if (loc_dt and active_mission.telemetry_consent and not (i.case_id or "").startswith("DEMO-")
                and active_mission.latitude is not None and active_mission.longitude is not None):
            age_seconds = location_age_seconds(loc_dt)
            if age_seconds is not None:
                ambulance_loc = {
                    "latitude": active_mission.latitude,
                    "longitude": active_mission.longitude,
                    "location_at": format_ts(loc_dt),
                    "accuracy_meters": active_mission.location_accuracy_meters,
                    "stale": age_seconds > STALE_TELEMETRY_THRESHOLD_SECONDS,
                    "age_seconds": round(age_seconds, 1),
                }

        if active_mission.status == "en_route":
            eta_label = "ETA unavailable"
            if ambulance_loc and not ambulance_loc["stale"]:
                distance_meters = active_mission.decision_distance_meters
                live_route = recent_live_route(active_mission.id, i.latitude, i.longitude)
                if live_route:
                    eta_source = "live_road"
                    eta_seconds = live_route["duration_seconds"]
                    distance_meters = live_route["distance_meters"]
                    route_polyline = live_route["polyline"]
                    eta_label = f"{max(1, round(eta_seconds / 60))} min from recent GPS"
                elif active_mission.decision_routing_provider in ROAD_PROVIDERS:
                    if active_mission.decision_eta_seconds is not None:
                        eta_source = "dispatch"
                        eta_seconds = active_mission.decision_eta_seconds
                        eta_label = f"{max(1, round(eta_seconds / 60))} min at dispatch"
                    if active_mission.decision_route_polyline:
                        try:
                            route_polyline = json.loads(active_mission.decision_route_polyline)
                        except (ValueError, TypeError):
                            pass

    incident_loc = None
    if i.latitude is not None and i.longitude is not None:
        incident_loc = {
            "latitude": i.latitude,
            "longitude": i.longitude,
        }

    if i.status in DISPATCH_TERMINAL_STATES:
        response_stage = i.status
    elif active_mission:
        response_stage = active_mission.status
    else:
        current_assignment = db.scalar(select(Mission.status).where(
            Mission.incident_id == i.id, Mission.status.in_(("assigned", "acknowledged")),
        ).order_by(case((Mission.status == "acknowledged", 0), else_=1)).limit(1))
        external = current_external_response(db, i.id)
        external_stage = {
            "accepted": "external_response_accepted",
            "completed": "external_response_completed",
        }.get(external.payload["state"]) if external else None
        response_stage = current_assignment or external_stage or (
            "handover" if i.status in ("hospital_handover", "handover")
            else "dispatch_review" if i.dispatch_owner_id or i.status not in ("reported", "submitted", "pending_verification")
            else "received"
        )

    config = settings()
    timestamp = now()
    intake_overdue = (
        response_stage == "received" and (
            i.intake_coverage == "covered"
            or (i.intake_coverage == "location_unknown" and config.pilot_dispatch_enforced and config.dispatch_intake_backup_email)
        )
        and i.created_at <= timestamp - timedelta(minutes=config.dispatch_owner_acknowledgement_minutes)
    )
    crew_overdue = response_stage == "assigned" and db.scalar(select(Mission.id).where(
        Mission.incident_id == i.id, Mission.status == "assigned",
        func.coalesce(Mission.dispatched_at, Mission.created_at) <= timestamp - timedelta(minutes=config.crew_acknowledgement_minutes),
    ).limit(1)) is not None

    meeting = latest_meeting_location(db, i.id) if i.status not in DISPATCH_TERMINAL_STATES else None
    return {
        "status": i.status,
        "response_stage": response_stage,
        "response_attention": (
            "acknowledgement_overdue" if intake_overdue or crew_overdue
            else "outside_coverage" if i.intake_coverage == "outside" and response_stage in ("received", "dispatch_review")
            else None
        ),
        "response_locations": {
            "caller_gps_received": bool(meeting and meeting["latitude"] is not None),
            "landmark_received": bool(meeting and meeting["landmark"]),
            "crew_entrance": meeting["entrance"] if meeting else None,
        },
        "tracking_expires_at": format_ts(i.tracking_expires_at),
        "case_id": i.case_id,
        "created_at": format_ts(i.created_at),
        "timeline": [{"kind": kind, "at": format_ts(at)} for kind, at in public_tracking_milestones(db, i.id)],
        "eta_label": eta_label,
        "eta_seconds": eta_seconds,
        "eta_source": eta_source,
        "distance_meters": distance_meters,
        "route_polyline": route_polyline,
        "responder": responder_info,
        "ambulance_location": ambulance_loc,
        "incident_location": incident_loc,
        "hospital_coordination": public_hospital_coordination(db, i),
        "tracking_updates": published_tracking_updates(db, i.id),
    }


def tracking_share_metadata(share: TrackingShare):
    return {
        "id": share.id,
        "created_at": share.created_at.astimezone(timezone.utc),
        "expires_at": share.expires_at.astimezone(timezone.utc),
    }


def active_tracking_shares(incident_id: str):
    return select(TrackingShare).where(
        TrackingShare.incident_id == incident_id,
        TrackingShare.revoked_at.is_(None),
        TrackingShare.expires_at > now(),
    )


@router.get("/public/track/{code}/shares")
def list_tracking_shares(code: str, request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    limited("tracking-shares:" + (request.client.host if request.client else "unknown"), 60, 60)
    incident = tracked(db, code)
    shares = db.scalars(active_tracking_shares(incident.id).order_by(TrackingShare.created_at.desc()))
    return [tracking_share_metadata(share) for share in shares]


@router.post("/public/track/{code}/shares", status_code=201)
def create_tracking_share(code: str, request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    limited("tracking-share-create:" + (request.client.host if request.client else "unknown"), 20, 3600)
    incident = tracked(db, code, lock=True)
    if len(db.scalars(active_tracking_shares(incident.id).limit(5)).all()) >= 5:
        raise HTTPException(409, "Revoke an existing link before creating another")
    token = secrets.token_urlsafe(32)
    share = TrackingShare(incident_id=incident.id, token_hash=digest(token), expires_at=now() + timedelta(hours=24))
    db.add(share)
    db.flush()
    record(db, "tracking.share_created", incident, share_id=share.id)
    result = {**tracking_share_metadata(share), "token": token}
    db.commit()
    return result


@router.delete("/public/track/{code}/shares/{share_id}")
def revoke_tracking_share(code: str, share_id: UUID, request: Request, db=Depends(get_db)):
    limited("tracking-share-revoke:" + (request.client.host if request.client else "unknown"), 30, 3600)
    incident = tracked(db, code, lock=True)
    share = db.scalar(select(TrackingShare).where(
        TrackingShare.id == str(share_id), TrackingShare.incident_id == incident.id,
    ))
    if not share:
        raise HTTPException(404, "Share not found")
    if share.revoked_at is None:
        share.revoked_at = now()
        record(db, "tracking.share_revoked", incident, share_id=share.id)
        db.commit()
    return {"status": "revoked"}


class SharedTrackingRequest(BaseModel):
    token: str = Field(min_length=43, max_length=43, pattern=r"^[A-Za-z0-9_-]+$")


@router.post("/public/shared-tracking")
def shared_tracking(data: SharedTrackingRequest, request: Request, response: Response, db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    limited("shared-tracking:" + (request.client.host if request.client else "unknown"), 60, 60)
    incident = db.scalar(select(Incident).join(TrackingShare).where(
        TrackingShare.token_hash == digest(data.token),
        TrackingShare.revoked_at.is_(None),
        TrackingShare.expires_at > now(),
    ))
    if not incident:
        raise HTTPException(404, "This status link is unavailable")
    return {"case_id": incident.case_id, "status": incident.status}


@router.post("/public/track/{code}/notes")
def add_note(code: str, data: Note, request: Request, db=Depends(get_db)):
    limited("note:" + request.client.host, 20, 3600)
    i = tracked(db, code, lock=True)
    if i.status in ("closed", "duplicate"):
        raise HTTPException(409, "This incident no longer accepts updates")
    db.add(Report(incident_id=i.id, text=data.text))
    record(db, "report.added", i)
    db.commit()
    return {"message": "Update received"}


@router.post("/public/track/{code}/meeting-location")
def update_meeting_location(code: str, data: MeetingLocationUpdate, request: Request, db=Depends(get_db)):
    limited("meeting-location:" + (request.client.host if request.client else "unknown"), 20, 3600)
    incident = tracked(db, code, lock=True)
    key = str(data.request_key)
    previous = db.scalar(select(ReporterMeetingLocation).where(
        ReporterMeetingLocation.incident_id == incident.id, ReporterMeetingLocation.request_key == key,
    ))
    location = (data.landmark, data.latitude, data.longitude, data.entrance)
    if previous:
        if (previous.landmark, previous.latitude, previous.longitude, previous.entrance) != location:
            raise HTTPException(409, "This update key has already been used for another location")
        return {"status": "received"}
    if incident.status in ("closed", "resolved", "rejected", "duplicate"):
        raise HTTPException(409, "This incident no longer accepts location updates")
    db.add(ReporterMeetingLocation(
        incident_id=incident.id, request_key=key, **meeting_location_fields(data),
    ))
    record(db, "reporter.meeting_location_received", incident)
    db.commit()
    return {"status": "received"}


CANCELLATION_EVENTS = ("incident.cancellation_requested", "incident.cancellation_accepted", "incident.cancellation_declined")


def latest_cancellation_event(db, incident_id: str):
    return db.scalar(select(Event.kind).where(
        Event.incident_id == incident_id, Event.kind.in_(CANCELLATION_EVENTS)
    ).order_by(Event.id.desc()).limit(1))


@router.post("/public/track/{code}/cancellation-request")
def request_cancellation(code: str, data: Note, request: Request, db=Depends(get_db)):
    limited("cancellation:" + (request.client.host if request.client else "unknown"), 20, 3600)
    incident = tracked(db, code, lock=True)
    if len(data.text.strip()) < 3:
        raise HTTPException(422, "Enter a cancellation reason")
    if incident.status in ("closed", "resolved", "rejected", "duplicate"):
        raise HTTPException(409, "This incident no longer accepts cancellation requests")
    if latest_cancellation_event(db, incident.id) != CANCELLATION_EVENTS[0]:
        record(db, CANCELLATION_EVENTS[0], incident, note=data.text.strip())
        db.commit()
    return {"status": "pending_review"}


class CancellationReview(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    decision: Literal["accept", "decline"]
    reason: str = Field(min_length=3, max_length=1000)


@router.post("/incidents/{id}/cancellation-review")
def review_cancellation(id: str, data: CancellationReview, user=Depends(roles(*OPS)), db=Depends(get_db)):
    incident = get_incident(db, id, user, True)
    if latest_cancellation_event(db, incident.id) != CANCELLATION_EVENTS[0]:
        raise HTTPException(409, "There is no pending cancellation request")
    if data.decision == "accept":
        require_external_response_settled(db, incident.id)
        if incident.status not in ("reported", "submitted", "pending_verification", "verified"):
            raise HTTPException(409, "Review the operational incident before accepting cancellation")
        if db.scalar(select(Mission.id).where(Mission.incident_id == incident.id,
                Mission.status.not_in(("completed", "cancelled"))).limit(1)) or db.scalar(
            select(Referral.id).where(Referral.incident_id == incident.id,
                Referral.status.in_(("pending", "accepted", "arrived"))).limit(1)):
            raise HTTPException(409, "Resolve all active missions and referrals before accepting cancellation")
        previous = incident.status
        incident.status = "rejected"
        db.add(IncidentStatusHistory(incident_id=incident.id, previous_status=previous,
            new_status=incident.status, actor_id=user.id, notes=data.reason))
    event = CANCELLATION_EVENTS[1] if data.decision == "accept" else CANCELLATION_EVENTS[2]
    record(db, event, incident, user, note=data.reason)
    db.commit()
    return {"status": incident.status}


@router.get("/incidents")
def incidents(
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    status: str | None = None,
    hospital_id: str | None = None,
    pending_cancellation: bool = False,
    user=Depends(roles(*STAFF)),
    db=Depends(get_db),
):
    q = select(Incident)
    target_hosp = hospital_id or user.hospital_id
    if user.role == "responder":
        q = q.where(Incident.id.in_(
            select(Mission.incident_id).where(Mission.responder_id == user.id)
        ))
    elif user.role == "hospital":
        allowed_hospitals = hospital_scope(user, hospital_id)
        q = q.where(or_(
            Incident.hospital_id.in_(allowed_hospitals),
            Incident.id.in_(select(Referral.incident_id).join(Capacity).join(Department)
                            .where(Department.hospital_id.in_(allowed_hospitals))),
        ))
    elif user.role != "admin":
        organization_scope = Incident.organization_id == user.organization_id
        if user.role == "operator":
            organization_scope = or_(organization_scope, Incident.organization_id.is_(None))
        q = q.where(organization_scope)
        if target_hosp:
            q = q.where(Incident.hospital_id == target_hosp)
    elif hospital_id:
        q = q.where(
            or_(
                Incident.hospital_id == hospital_id,
                Incident.id.in_(
                    select(Referral.incident_id)
                    .join(Capacity)
                    .join(Department)
                    .where(Department.hospital_id == hospital_id)
                ),
            )
        )
    if pending_cancellation:
        if user.role not in OPS:
            raise HTTPException(403, "Cancellation review requires dispatch access")
        latest = select(Event.kind).where(
            Event.incident_id == Incident.id, Event.kind.in_(CANCELLATION_EVENTS)
        ).order_by(Event.id.desc()).limit(1).scalar_subquery()
        q = q.where(latest == CANCELLATION_EVENTS[0],
                    Incident.status.not_in(("closed", "resolved", "rejected", "duplicate")))
    if status:
        q = q.where(Incident.status == status)
    count = db.scalar(select(func.count()).select_from(q.subquery()))
    items = []
    for inc in db.scalars(q.order_by(Incident.created_at.desc()).offset(offset).limit(limit)):
        d = serial(inc)
        if inc.hospital_id:
            hosp = db.get(Hospital, inc.hospital_id)
            d["hospital_name"] = hosp.name if hosp else None
        else:
            d["hospital_name"] = None
        items.append(d)
    return {
        "items": items,
        "total": count,
    }


@router.get("/incidents/{id}")
def detail(id: str, response: Response, user=Depends(roles(*STAFF)), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    i = get_incident(db, id, user)
    mission_query = (
        select(Mission)
        .where(Mission.incident_id == i.id)
        .order_by(
            case((Mission.status.in_(["cancelled", "completed"]), 1), else_=0),
            Mission.created_at.desc(),
            Mission.id.desc(),
        )
    )
    if user.role == "responder":
        mission_query = mission_query.where(Mission.responder_id == user.id)
    if user.role in OPS:
        active_missions = [
            serialize_mission_details(db, mission)
            for mission in db.scalars(mission_query.where(Mission.status.not_in(("cancelled", "completed"))))
        ]
    else:
        active_missions = []
    if active_missions:
        mission_data = active_missions[0]
    elif user.role == "hospital":
        mission_data = None
    else:
        mission = db.scalar(mission_query.limit(1))
        mission_data = serialize_mission_details(db, mission) if mission else None

    referral_query = scoped_referrals(select(Referral).where(Referral.incident_id == i.id), user)
    ref = db.scalar(referral_query.order_by(Referral.created_at.desc(), Referral.id.desc()).limit(1))
    ref_data = None
    if ref:
        cap = db.get(Capacity, ref.capacity_id) if ref.capacity_id else None
        dept = db.get(Department, cap.department_id) if cap else None
        hosp = db.get(Hospital, dept.hospital_id) if dept else None
        ref_data = {
            **serial(ref),
            "hospital_name": hosp.name if hosp else None,
            "hospital_address": hosp.address if hosp else None,
            "hospital_phone": hosp.emergency_phone if hosp else None,
            "hospital_type": hosp.hospital_type if hosp else None,
            "hospital_latitude": hosp.latitude if hosp else None,
            "hospital_longitude": hosp.longitude if hosp else None,
        }

    dispatch_history = []
    meeting_location = latest_meeting_location(db, i.id) if user.role in OPS else None
    shared_contacts = None
    if user.role in OPS:
        if i.status not in CONTACT_SHARING_TERMINAL_STATES and (user.role == "admin" or (i.organization_id and i.organization_id == user.organization_id)):
            shared_contacts = incident_contact_share_data(db, i.id)
        dispatch_history = [
            {
                "id": mission.id,
                "registration": registration,
                "status": mission.status,
                "dispatched_at": mission.dispatched_at or mission.created_at,
                "cancelled_at": mission.cancelled_at,
                "cancel_reason": mission.cancel_reason,
            }
            for mission, registration in db.execute(
                select(Mission, Ambulance.registration)
                .join(Ambulance, Ambulance.id == Mission.ambulance_id)
                .where(Mission.incident_id == i.id)
                .order_by(Mission.created_at.desc(), Mission.id.desc())
            )
        ]

    return {
        **serial(i),
        "triage_summary": {} if user.role in ("hospital", "responder") else i.triage_summary,
        "mission": mission_data,
        "active_missions": active_missions,
        "dispatch_history": dispatch_history,
        "reporter_meeting_location": meeting_location,
        "shared_emergency_contacts": shared_contacts,
        "tracking_updates": published_tracking_updates(db, i.id) if user.role in OPS else [],
        "dispatch_ownership": dispatch_ownership_view(db, i, user) if user.role in OPS else None,
        "referral": ref_data,
        "reports": [
            serial(r) for r in db.scalars(select(Report).where(Report.incident_id == i.id).order_by(Report.created_at))
        ],
        "events": [serial(e) for e in incident_events(db, i.id, user)],
    }


@router.post("/incidents/{id}/verify")
def verify(id: str, data: Verify, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    if i.status not in ("reported", "submitted", "pending_verification"):
        raise HTTPException(409, "Only reported incidents can be verified")
    if not user.organization_id:
        raise HTTPException(409, "An operational organization is required")
    old_status = i.status
    i.organization_id = i.organization_id or user.organization_id
    if i.dispatch_owner_id is None and i.organization_id == user.organization_id:
        set_dispatch_owner(db, i, user)
    i.status = "verified"
    i.priority = data.priority
    if data.casualties_count is not None:
        i.casualties_count = data.casualties_count
    db.add(
        IncidentStatusHistory(
            incident_id=i.id,
            previous_status=old_status,
            new_status="verified",
            actor_id=user.id,
            notes=data.note,
        )
    )
    record(db, "incident.verified", i, user, note=data.note, priority=data.priority)
    if settings().police_alert_drill_enabled:
        from .police_handoff import queue_police_alert_drill

        queue_police_alert_drill(db, i, user)
    db.commit()
    return serial(i)


class StatusUpdate(BaseModel):
    status: Literal[
        "submitted",
        "pending_verification",
        "reported",
        "verified",
        "dispatched",
        "en_route",
        "on_scene",
        "transporting",
        "hospital_handover",
        "handover",
        "active",
        "resolved",
        "closed",
        "rejected",
        "duplicate",
    ]
    note: str = Field(default="", max_length=1000)


TERMINAL_PATIENT_OUTCOMES = ("handed_over", "no_transport_required")


def require_incident_ready_to_close(db, incident: Incident, user, text: str):
    external = require_external_response_settled(db, incident.id)
    if can_close_external_only(db, incident.id, external):
        if incident.dispatch_owner_id != user.id:
            raise HTTPException(403, "The case owner must close an external response")
        if len(text.strip()) < 3:
            raise HTTPException(422, "Record the closure summary")
        return
    completed = db.scalar(
        select(Mission.id).where(Mission.incident_id == incident.id, Mission.status == "completed").limit(1)
    )
    non_transport_only = db.scalar(select(Patient.id).where(
        Patient.incident_id == incident.id, Patient.arrival_status == "no_transport_required",
        Patient.non_transport_recorded_at.is_not(None),
    ).limit(1)) and not db.scalar(select(Patient.id).where(
        Patient.incident_id == incident.id, Patient.arrival_status != "no_transport_required",
    ).limit(1))
    if not completed or (incident.status != "handover" and not non_transport_only):
        raise HTTPException(409, "Complete the mission and document its patient outcomes before closure")
    if db.scalar(select(Mission.id).where(
        Mission.incident_id == incident.id, Mission.status.not_in(("cancelled", "completed"))
    ).limit(1)):
        raise HTTPException(409, "Complete or cancel all remaining missions before closure")
    if db.scalar(select(Patient.id).where(
        Patient.incident_id == incident.id, Patient.arrival_status.not_in(TERMINAL_PATIENT_OUTCOMES)
    ).limit(1)):
        raise HTTPException(409, "Record handover or a documented non-transport outcome for every patient before closure")
    if db.scalar(select(Referral.id).where(
        Referral.incident_id == incident.id, Referral.status.in_(("pending", "accepted", "arrived"))
    ).limit(1)):
        raise HTTPException(409, "Resolve all open hospital referrals before closure")


@router.post("/incidents/{id}/status")
def update_status(id: str, data: StatusUpdate, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    old_status = i.status
    if data.status == "closed":
        require_incident_ready_to_close(db, i, user, data.note)
    elif data.status in DISPATCH_TERMINAL_STATES:
        external = require_external_response_settled(db, i.id)
        if data.status == "resolved" and external and external.payload["state"] == "completed":
            raise HTTPException(409, "Close the incident with the documented outcome")
    if data.status in ("rejected", "duplicate") and not data.note.strip():
        raise HTTPException(422, "A mandatory reason note is required when rejecting or marking duplicate")
    i.status = data.status
    db.add(
        IncidentStatusHistory(
            incident_id=i.id,
            previous_status=old_status,
            new_status=i.status,
            actor_id=user.id,
            notes=data.note,
        )
    )
    record(db, f"incident.{data.status}", i, user, previous_status=old_status, note=data.note)
    db.commit()
    return serial(i)


@router.post("/incidents/{id}/acknowledge")
def acknowledge(id: str, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    require_dispatch_ownership_scope(i, user)
    if i.dispatch_owner_id == user.id:
        return {"message": "Incident acknowledged", "id": i.id, "status": i.status}
    if i.dispatch_owner_id:
        raise HTTPException(409, "Another operator owns this case. Use a handoff to change its owner.")
    set_dispatch_owner(db, i, user)
    db.add(
        IncidentStatusHistory(
            incident_id=i.id,
            previous_status=i.status,
            new_status=i.status,
            actor_id=user.id,
            notes="Incident acknowledged by operator",
        )
    )
    record(db, "incident.acknowledged", i, user)
    db.commit()
    return {"message": "Incident acknowledged", "id": i.id, "status": i.status}


def require_dispatch_ownership_scope(incident, user):
    if not user.organization_id or incident.organization_id not in (None, user.organization_id):
        raise HTTPException(404, "Incident not found in this dispatch organization")
    if incident.status in DISPATCH_TERMINAL_STATES:
        raise HTTPException(409, "This incident no longer needs an owner")


def set_dispatch_owner(db, incident, user, reason=None):
    previous = incident.dispatch_owner_id
    incident.organization_id = incident.organization_id or user.organization_id
    incident.dispatch_owner_id = user.id
    incident.dispatch_owner_since = now()
    incident.dispatch_transfer_id = None
    incident.dispatch_transfer_since = None
    record(db, "dispatch.ownership_accepted", incident, user, previous_owner_id=previous, reason=reason)


def external_response_history(incident_id):
    return select(Event).where(Event.incident_id == incident_id, Event.kind == EXTERNAL_HANDOFF_EVENT)


def current_external_response(db, incident_id):
    return db.scalar(external_response_history(incident_id).order_by(Event.id.desc()).limit(1))


def require_external_response_settled(db, incident_id):
    current = current_external_response(db, incident_id)
    if current and current.payload["state"] in ("requested", "accepted"):
        raise HTTPException(409, "Settle the open external response before finalizing the incident")
    return current


def can_close_external_only(db, incident_id, external):
    return bool(
        external and external.payload["state"] == "completed"
        and not db.scalar(select(Mission.id).where(
            Mission.incident_id == incident_id, Mission.status != "cancelled",
        ).limit(1))
        and not db.scalar(select(Patient.id).where(Patient.incident_id == incident_id).limit(1))
        and not db.scalar(select(Referral.id).where(
            Referral.incident_id == incident_id, Referral.status.in_(("pending", "accepted", "arrived")),
        ).limit(1))
    )


class ExternalResponseChange(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    request_id: UUID4
    state: Literal["requested", "accepted", "declined", "cancelled", "completed"]
    provider: str | None = Field(default=None, min_length=2, max_length=120)
    channel: Literal["phone", "radio", "partner_console"] | None = None
    confirmation: str | None = Field(default=None, min_length=2, max_length=120)
    note: str = Field(min_length=3, max_length=500)
    version: int | None = Field(default=None, ge=1)


def change_external_response(db, incident, user, data: ExternalResponseChange):
    if incident.dispatch_owner_id != user.id:
        raise HTTPException(403, "Only the current case owner can record an external response")

    current = current_external_response(db, incident.id)
    request_id = str(data.request_id)
    if data.state == "requested":
        if not data.provider or not data.channel or data.version is not None or data.confirmation is not None:
            raise HTTPException(422, "Provide the partner desk, contact channel and request details")
        replay = db.scalar(external_response_history(incident.id).where(
            Event.payload["request_id"].as_string() == request_id,
            Event.payload["state"].as_string() == "requested",
        ).limit(1))
        if replay:
            if (replay.payload["provider"], replay.payload["channel"], replay.payload["note"]) != (
                data.provider, data.channel, data.note,
            ):
                raise HTTPException(409, "This request reference already belongs to a different contact attempt")
            return
        if current and current.payload["state"] in ("requested", "accepted"):
            raise HTTPException(409, "Resolve the open external response before recording another request")
        record(db, EXTERNAL_HANDOFF_EVENT, incident, user, request_id=request_id, state=data.state,
               provider=data.provider, channel=data.channel, note=data.note, confirmation=None, prior_version=None)
        return

    if not current or current.payload["request_id"] != request_id:
        raise HTTPException(409, "The external response has changed. Refresh before recording an outcome.")
    if data.provider is not None or data.channel is not None:
        raise HTTPException(422, "Keep the partner and contact channel from the original request")
    previous = current.payload
    if (previous["prior_version"] == data.version and previous["state"] == data.state
            and previous["note"] == data.note and previous["confirmation"] == data.confirmation):
        return
    if current.id != data.version or data.state not in {
        "requested": ("accepted", "declined", "cancelled"), "accepted": ("completed", "cancelled"),
    }.get(previous["state"], ()):
        raise HTTPException(409, "The response has changed or this transition is unavailable. Refresh the case.")
    requires_confirmation = data.state in ("accepted", "completed") or (
        data.state == "cancelled" and previous["state"] == "accepted"
    )
    if requires_confirmation and not data.confirmation:
        raise HTTPException(422, "Enter the partner's confirmation reference or duty staff name")
    record(db, EXTERNAL_HANDOFF_EVENT, incident, user, request_id=request_id, state=data.state,
           provider=previous["provider"], channel=previous["channel"], note=data.note,
           confirmation=data.confirmation, prior_version=current.id)


def dispatch_ownership_view(db, incident, user):
    owner = db.get(User, incident.dispatch_owner_id) if incident.dispatch_owner_id else None
    recipient = db.get(User, incident.dispatch_transfer_id) if incident.dispatch_transfer_id else None
    candidates = []
    if incident.dispatch_owner_id == user.id and not recipient and incident.status not in DISPATCH_TERMINAL_STATES:
        candidates = [{"id": staff_id, "name": name} for staff_id, name in db.execute(
            select(User.id, User.name).join(Membership, Membership.user_id == User.id).where(
                Membership.organization_id == incident.organization_id, Membership.role_id.in_(OPS),
                User.verified.is_(True), User.suspended.is_(False), User.id != user.id,
            ).order_by(User.name, User.id)
        )]
    external = current_external_response(db, incident.id)
    return {
        "external_response": {**external.payload, "version": external.id, "updated_at": external.created_at} if external else None,
        "can_close_external_only": can_close_external_only(db, incident.id, external),
        "owner": {"id": owner.id, "name": owner.name} if owner else None,
        "owner_since": incident.dispatch_owner_since.astimezone(timezone.utc) if owner and incident.dispatch_owner_since else None,
        "handoff_recipient": {"id": recipient.id, "name": recipient.name} if recipient else None,
        "handoff_since": incident.dispatch_transfer_since.astimezone(timezone.utc) if recipient and incident.dispatch_transfer_since else None,
        "handoff_candidates": candidates,
    }


class ConfirmIncidentLocation(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    source: Literal["caller_confirmed", "verified_pickup_point"]


def confirm_incident_location(db, incident, user, data: ConfirmIncidentLocation):
    if incident.dispatch_owner_id != user.id or incident.organization_id != user.organization_id:
        raise HTTPException(403, "Take ownership before confirming the incident location")
    if (incident.status not in ("reported", "submitted", "pending_verification", "verified")
            or incident.intake_coverage != "location_unknown"
            or (incident.latitude is not None and incident.longitude is not None)):
        raise HTTPException(409, "Only a case awaiting location review can receive a confirmed pin")
    current = now()
    if not any(
        area.organization_id == incident.organization_id
        and area_covers_incident(area, data.latitude, data.longitude, incident.category, current)
        for area, _ in staffed_coverage_areas(db, current)
    ):
        raise HTTPException(409, "The confirmed location is outside this desk's staffed coverage. Use the agreed fallback.")
    incident.latitude = data.latitude
    incident.longitude = data.longitude
    incident.intake_coverage = "covered"
    record(db, "dispatch.location_confirmed", incident, user, source=data.source)


class DispatchOwnershipChange(BaseModel):
    action: Literal["request_handoff", "accept_handoff", "cancel_handoff", "supervisor_takeover", "log_fallback", "confirm_location", "external_response"]
    location: ConfirmIncidentLocation | None = None
    external_response: ExternalResponseChange | None = None
    recipient_id: str | None = Field(default=None, max_length=36)
    reason: str = Field(default="", max_length=500)
    channel: Literal["supervisor", "emergency_control_room", "crew_phone_or_radio", "hospital_phone", "police_control_room"] | None = None


@router.post("/incidents/{id}/dispatch-ownership")
def change_dispatch_ownership(id: str, data: DispatchOwnershipChange, user=Depends(roles(*OPS)), db=Depends(get_db)):
    incident = get_incident(db, id, user, True)
    require_dispatch_ownership_scope(incident, user)
    reason = data.reason.strip()
    if data.action == "external_response":
        if data.external_response is None:
            raise HTTPException(422, "Provide the external response update")
        change_external_response(db, incident, user, data.external_response)
    elif data.action == "confirm_location":
        if data.location is None:
            raise HTTPException(422, "Provide a confirmed incident location")
        confirm_incident_location(db, incident, user, data.location)
    elif data.action == "accept_handoff":
        if incident.dispatch_owner_id == user.id:
            return dispatch_ownership_view(db, incident, user)
        if incident.dispatch_transfer_id != user.id:
            raise HTTPException(409, "No pending handoff is assigned to you")
        set_dispatch_owner(db, incident, user)
    elif data.action == "supervisor_takeover":
        if user.role != "admin":
            raise HTTPException(403, "Supervisor permission is required")
        if not reason:
            raise HTTPException(422, "Record why the supervisor took over")
        if incident.dispatch_owner_id != user.id:
            set_dispatch_owner(db, incident, user, reason)
    elif data.action == "log_fallback":
        if incident.dispatch_owner_id != user.id and user.role != "admin":
            raise HTTPException(403, "The case owner or a supervisor can log fallback contact")
        if not incident.organization_id or not data.channel or not reason:
            raise HTTPException(422, "Record the channel and the outcome of the contact attempt")
        record(db, "dispatch.ownership_fallback_logged", incident, user, channel=data.channel, note=reason)
    else:
        if incident.dispatch_owner_id != user.id:
            raise HTTPException(403, "Only the current owner can request or cancel a handoff")
        if data.action == "request_handoff":
            recipient = db.get(User, data.recipient_id) if data.recipient_id else None
            if not recipient or recipient.organization_id != user.organization_id or recipient.role not in OPS or recipient.suspended or not recipient.verified:
                raise HTTPException(404, "Active dispatch staff member not found")
            if recipient.id == user.id:
                raise HTTPException(422, "Choose a different staff member")
            if incident.dispatch_transfer_id == recipient.id:
                return dispatch_ownership_view(db, incident, user)
            if incident.dispatch_transfer_id:
                raise HTTPException(409, "Cancel the pending handoff before choosing another recipient")
            incident.dispatch_transfer_id = recipient.id
            incident.dispatch_transfer_since = now()
            record(db, "dispatch.ownership_handoff_requested", incident, user, recipient_id=recipient.id)
        elif incident.dispatch_transfer_id:
            record(db, "dispatch.ownership_handoff_cancelled", incident, user, recipient_id=incident.dispatch_transfer_id)
            incident.dispatch_transfer_id = None
            incident.dispatch_transfer_since = None
    db.commit()
    return dispatch_ownership_view(db, incident, user)


@router.post("/incidents/{id}/priority")
def prioritize(id: str, data: Verify, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    if i.status in ("reported", "closed", "duplicate"):
        raise HTTPException(409, "Incident must be open and verified")
    i.priority = data.priority
    record(db, "incident.escalated", i, user, **data.model_dump())
    db.commit()
    return serial(i)


@router.post("/incidents/{id}/duplicate")
def duplicate(id: str, data: Duplicate, user=Depends(roles(*OPS)), db=Depends(get_db)):
    if id == data.duplicate_of:
        raise HTTPException(422, "An incident cannot duplicate itself")
    i = get_incident(db, id, user, True)
    target = get_incident(db, data.duplicate_of, user)
    if i.status != "reported" or target.status in ("duplicate", "closed") or not target.organization_id:
        raise HTTPException(409, "Link an unverified report to an active verified incident")
    require_external_response_settled(db, i.id)
    i.organization_id = target.organization_id
    i.duplicate_of = target.id
    i.status = "duplicate"
    record(db, "incident.duplicate", i, user, **data.model_dump())
    db.commit()
    return serial(i)


@router.post("/incidents/{id}/dispatch", status_code=201)
def dispatch(id: str, data: Dispatch, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    if i.status not in ("reported", "verified", "active") and not (i.status == "dispatched" and data.patient_ids):
        raise HTTPException(409, "Verify or activate the incident before dispatch")
    a = db.scalar(select(Ambulance).where(Ambulance.id == data.ambulance_id).with_for_update())
    r = db.scalar(select(User).where(User.id == data.responder_id).with_for_update())
    if not a or not a.active or not r or r.role != "responder" or r.suspended or not r.verified:
        raise HTTPException(422, "Select an active ambulance and verified responder")
    organization_id = i.organization_id or user.organization_id
    if not organization_id or a.organization_id != organization_id or r.organization_id != organization_id:
        raise HTTPException(404, "Resource not found in incident organization")
    require_pilot_dispatch_coverage(db, i, organization_id)
    if i.dispatch_owner_id is None and user.organization_id == organization_id:
        set_dispatch_owner(db, i, user)
    if db.scalar(
        select(Mission.id).where(
            ~Mission.status.in_(["completed", "cancelled"]), or_(Mission.ambulance_id == a.id, Mission.responder_id == r.id)
        )
    ):
        raise HTTPException(409, "A selected resource is already assigned")
    check_shift_assignment(db, a, r)
    patients = []
    if data.patient_ids:
        patient_ids = set(data.patient_ids)
        if len(patient_ids) > a.patient_capacity:
            raise HTTPException(409, "Selected patients exceed ambulance capacity")
        patients = db.scalars(select(Patient).where(
            Patient.id.in_(patient_ids), Patient.incident_id == i.id
        ).with_for_update()).all()
        if len(patients) != len(patient_ids):
            raise HTTPException(404, "Patient not found in this incident")
        for patient in patients:
            previous = db.get(Mission, patient.mission_id) if patient.mission_id else None
            if patient.arrival_status in TERMINAL_PATIENT_OUTCOMES:
                raise HTTPException(409, "A selected patient already has a final outcome")
            if previous and previous.status != "cancelled":
                raise HTTPException(409, "A selected patient already has a transport assignment")
    m = Mission(
        incident_id=i.id,
        ambulance_id=a.id,
        responder_id=r.id,
        override_reason=data.override_reason,
    )
    m.dispatched_at = now()
    if data.override_reason:
        audit(db, "dispatch.override", i.id, user, reason=data.override_reason, ambulance_id=a.id)

    # Determine origin coordinates (from payload, ambulance's last location, or org hospital)
    origin = None
    if data.origin_lat is not None and data.origin_lng is not None:
        origin = (float(data.origin_lat), float(data.origin_lng))
    else:
        last_loc = db.execute(
            select(Mission.latitude, Mission.longitude)
            .where(Mission.ambulance_id == a.id, Mission.latitude.isnot(None), Mission.longitude.isnot(None))
            .order_by(Mission.location_at.desc().nullslast(), Mission.created_at.desc())
        ).first()
        if last_loc and last_loc[0] is not None and last_loc[1] is not None:
            origin = (float(last_loc[0]), float(last_loc[1]))
        elif a.current_latitude is not None and a.current_longitude is not None:
            origin = (float(a.current_latitude), float(a.current_longitude))
        else:
            hosp_loc = db.execute(
                select(Hospital.latitude, Hospital.longitude)
                .where(Hospital.organization_id == i.organization_id, Hospital.latitude.isnot(None), Hospital.longitude.isnot(None))
                .order_by(Hospital.created_at)
            ).first()
            if hosp_loc and hosp_loc[0] is not None and hosp_loc[1] is not None:
                origin = (float(hosp_loc[0]), float(hosp_loc[1]))

    # Determine destination coordinates
    destination = None
    if i.latitude is not None and i.longitude is not None:
        destination = (float(i.latitude), float(i.longitude))

    # Calculate route if both points known
    if origin and destination:
        try:
            route_res = asyncio.run(RoutingService().get_directions(origin, destination))
            m.decision_eta_seconds = int(route_res.duration_seconds) if route_res.duration_seconds is not None else None
            m.decision_distance_meters = float(route_res.distance_meters)
            m.decision_route_polyline = json.dumps(route_res.polyline)
            m.decision_routing_provider = route_res.provider
        except Exception:
            pass

    db.add(m)
    db.flush()
    for patient in patients:
        patient.mission_id = m.id

    if origin and destination and m.decision_distance_meters is not None:
        eta_rec = ETAPredictionRecord(
            target_type="mission",
            target_id=m.id,
            incident_id=i.id,
            provider=m.decision_routing_provider or "straight_line",
            origin_lat=origin[0],
            origin_lng=origin[1],
            dest_lat=destination[0],
            dest_lng=destination[1],
            predicted_duration_seconds=m.decision_eta_seconds,
            predicted_distance_meters=m.decision_distance_meters,
            straight_line=bool(m.decision_eta_seconds is None),
            predicted_at=m.dispatched_at or now(),
        )
        db.add(eta_rec)

    if i.status != "active":
        i.status = "dispatched"
    enqueue_mission_notification(db, m, "assignment")
    record(db, "mission.assigned", i, user, mission_id=m.id)
    db.commit()
    return serialize_mission_details(db, m)


def mission_referrals(db, mission, patient_ids):
    query = select(Referral).where(Referral.incident_id == mission.incident_id)
    if patient_ids:
        query = query.join(Patient, Patient.referral_id == Referral.id).where(
            Patient.id.in_(patient_ids), Referral.patient_id == Patient.id,
        )
    else:
        # Legacy incident-level referrals are only attributable to a single active mission.
        other_active = db.scalar(select(Mission.id).where(
            Mission.incident_id == mission.incident_id, Mission.id != mission.id,
            Mission.status.not_in(("completed", "cancelled")),
        ).limit(1))
        if other_active or mission.status in ("cancelled", "completed"):
            return []
        query = query.where(Referral.patient_id.is_(None)).limit(1)
    return db.scalars(query.order_by(Referral.created_at.desc(), Referral.id)).all()


def verified_emergency_entrance(hospital):
    if (hospital.verification_status.lower() == "approved" and hospital.emergency_access_verified_at
            and hospital.entrance_latitude is not None and hospital.entrance_longitude is not None):
        return hospital.entrance_latitude, hospital.entrance_longitude
    return None


def mission_hospital_destination(db, mission, referral):
    import urllib.parse

    capacity = db.get(Capacity, referral.capacity_id)
    department = db.get(Department, capacity.department_id) if capacity else None
    hospital = db.get(Hospital, department.hospital_id) if department else None
    if not hospital:
        return None

    destination = None
    reservation = db.scalar(select(Reservation).where(Reservation.referral_id == referral.id))
    expired = reservation and reservation.expires_at and reservation.expires_at <= now()
    verified_entrance = verified_emergency_entrance(hospital)
    if mission.status not in ("completed", "cancelled") and referral.status in ("accepted", "arrived") and not expired:
        if verified_entrance:
            destination = f"{verified_entrance[0]},{verified_entrance[1]}"
        elif hospital.latitude is not None and hospital.longitude is not None:
            destination = f"{hospital.latitude},{hospital.longitude}"
        elif hospital.address:
            destination = urllib.parse.quote(hospital.address, safe="")

    patient = db.get(Patient, referral.patient_id) if referral.patient_id else None
    return {
        "referral_id": referral.id, "patient_id": referral.patient_id,
        "patient_name": patient.name if patient else None, "referral_status": referral.status,
        "referral_notes": referral.notes,
        "reservation_expires_at": reservation.expires_at if reservation else None,
        "reservation_deadline_passed": bool(expired),
        "hospital_nav_url": f"https://www.google.com/maps/dir/?api=1&destination={destination}" if destination else None,
        "hospital": {
            "id": hospital.id, "name": hospital.name, "hospital_type": hospital.hospital_type,
            "address": hospital.address, "city": hospital.city, "emergency_phone": hospital.emergency_phone,
            "latitude": hospital.latitude, "longitude": hospital.longitude,
            "entrance_latitude": hospital.entrance_latitude if verified_entrance else None,
            "entrance_longitude": hospital.entrance_longitude if verified_entrance else None,
            "ambulance_access_instructions": hospital.ambulance_access_instructions,
            "emergency_access_verified_at": hospital.emergency_access_verified_at,
            "operating_status": hospital.operating_status, "department_name": department.name,
        },
    }


def serialize_mission_details(db, m: Mission) -> dict:
    import urllib.parse
    from .telemetry import STALE_TELEMETRY_THRESHOLD_SECONDS, location_age_seconds

    data = serial(m)
    age = location_age_seconds(m.location_at)
    data["gps_status"] = (
        "unavailable" if age is None or m.latitude is None or m.longitude is None
        else "stale" if age > STALE_TELEMETRY_THRESHOLD_SECONDS
        else "recent"
    )
    inc = db.get(Incident, m.incident_id)
    if inc:
        data["case_id"] = inc.case_id or inc.id[:8].upper()
        data["incident_category"] = inc.category
        data["incident_priority"] = inc.priority
        data["incident_description"] = inc.description
        data["incident_address"] = inc.address
        location = latest_meeting_location(db, inc.id)
        if location and location["entrance"]:
            data["crew_entrance"] = location["entrance"]
            data["crew_entrance_nav_url"] = (
                f'https://www.google.com/maps/dir/?api=1&destination={location["entrance_latitude"]},{location["entrance_longitude"]}'
            )

        data["incident_latitude"] = inc.latitude
        data["incident_longitude"] = inc.longitude
        data["incident_status"] = inc.status
        data["caller_name"] = None
        data["caller_phone"] = inc.citizen_contact
        data["citizen_contact"] = inc.citizen_contact
        data["casualties_count"] = inc.casualties_count
        data["injuries_description"] = inc.injuries_description
        data["immediate_hazards"] = inc.immediate_hazards
        if inc.latitude is not None and inc.longitude is not None:
            data["incident_nav_url"] = f"https://www.google.com/maps/dir/?api=1&destination={inc.latitude},{inc.longitude}"
        elif inc.address:
            data["incident_nav_url"] = f"https://www.google.com/maps/dir/?api=1&destination={urllib.parse.quote(inc.address)}"
        else:
            data["incident_nav_url"] = None

    amb = db.get(Ambulance, m.ambulance_id)
    if amb:
        data["ambulance_registration"] = amb.registration
        data["driver_name"] = amb.driver_name
        data["driver_phone"] = amb.driver_phone
        data["vehicle_type"] = amb.vehicle_type

    resp_user = db.get(User, m.responder_id)
    if resp_user:
        data["responder_name"] = resp_user.name
        data["responder_email"] = resp_user.email
        data["responder_phone"] = resp_user.phone
        if not data.get("driver_name"):
            data["driver_name"] = resp_user.name
        if not data.get("driver_phone"):
            data["driver_phone"] = resp_user.phone

    patients = db.scalars(select(Patient).where(Patient.mission_id == m.id)).all()
    data["assigned_patient_ids"] = [patient.id for patient in patients]
    data["can_complete_without_transport"] = bool(
        m.status == "on_scene" and patients and all(
            patient.arrival_status == "no_transport_required" and patient.non_transport_recorded_at
            for patient in patients
        )
    )
    data["decision_eta_seconds"] = m.decision_eta_seconds
    data["decision_distance_meters"] = m.decision_distance_meters
    polyline = []
    if m.decision_route_polyline:
        try:
            polyline = json.loads(m.decision_route_polyline)
        except Exception:
            polyline = []
    data["decision_route_polyline"] = polyline
    data["decision_routing_provider"] = m.decision_routing_provider
    data["dispatched_at"] = m.dispatched_at.isoformat() if m.dispatched_at else None
    data["arrived_at"] = m.arrived_at.isoformat() if m.arrived_at else None
    if m.decision_eta_seconds is not None:
        mins = max(1, round(m.decision_eta_seconds / 60))
        data["eta_label"] = f"{mins} min{'s' if mins != 1 else ''}"
    elif m.decision_distance_meters is not None:
        km = round(m.decision_distance_meters / 1000.0, 1)
        data["eta_label"] = f"ETA unavailable ({km} km straight line)"
    else:
        data["eta_label"] = "ETA unavailable"

    transport_patient_ids = [patient.id for patient in patients if patient.arrival_status != "no_transport_required"]
    referrals = mission_referrals(db, m, transport_patient_ids) if transport_patient_ids or not patients else []
    destinations = [result for referral in referrals if (result := mission_hospital_destination(db, m, referral))]
    data["hospital_destinations"] = destinations
    data.update(hospital=None, hospital_nav_url=None, referral_id=None, referral_status=None)
    if len(destinations) == 1:
        selected = destinations[0]
        referral = next(item for item in referrals if item.id == selected["referral_id"])
        data.update(
            hospital=selected["hospital"], hospital_nav_url=selected["hospital_nav_url"],
            referral_id=referral.id, referral_status=referral.status, referral_priority=referral.priority,
            referral_eta_minutes=referral.eta_minutes, referral_notes=referral.notes,
        )

    return data


def hospital_reservation_alerts(db, user, current_time):
    replacement = aliased(Referral)
    affected_patient = aliased(Patient)
    same_patient = replacement.patient_id.is_not_distinct_from(Referral.patient_id)
    later = or_(replacement.created_at > Referral.created_at,
                and_(replacement.created_at == Referral.created_at, replacement.id > Referral.id))
    related_replacements = select(replacement.id).where(
        replacement.incident_id == Referral.incident_id, same_patient, later,
    )
    superseded = related_replacements.where(
        replacement.status.in_(("accepted", "arrived", "handed_over", "expired", "cancelled")),
    ).exists()
    pending = related_replacements.where(replacement.status == "pending").exists()
    transporting = select(Mission.id).outerjoin(Patient, Patient.mission_id == Mission.id).where(
        Mission.incident_id == Incident.id, Mission.status == "transporting",
        or_(Referral.patient_id.is_(None), Patient.id == Referral.patient_id),
    ).correlate(Incident, Referral).exists()
    since = func.coalesce(Reservation.released_at, Reservation.expires_at, Referral.created_at)
    query = (
        select(Incident.id, Incident.case_id, Referral.id, Reservation.status, Hospital.name, affected_patient.name,
               since.label("since"), pending.label("pending"), transporting.label("transporting"))
        .join(Referral, Referral.incident_id == Incident.id)
        .join(Reservation, Reservation.referral_id == Referral.id)
        .outerjoin(affected_patient, affected_patient.id == Referral.patient_id)
        .join(Capacity, Capacity.id == Referral.capacity_id)
        .join(Department, Department.id == Capacity.department_id)
        .join(Hospital, Hospital.id == Department.hospital_id)
        .where(
            Incident.status.not_in(("closed", "resolved", "duplicate", "cancelled")),
            or_(
                Reservation.status.in_(("expired", "cancelled")),
                and_(Referral.status == "accepted", Reservation.status == "reserved",
                     Reservation.expires_at <= current_time),
            ),
            ~superseded,
        )
        .order_by(transporting.desc(), since, Referral.id)
        .limit(25)
    )
    if user.role != "admin":
        query = query.where(Incident.organization_id == user.organization_id)
    return [{
        "incident_id": incident_id, "case_id": case_id or incident_id[:8].upper(),
        "referral_id": referral_id,
        "kind": "reservation_cancelled" if status == "cancelled" else "reservation_expired",
        "recipient": recipient, "patient_name": patient_name, "waiting_since": timestamp.isoformat(),
        "replacement_pending": replacement_pending, "transport_in_progress": transport_in_progress,
    } for incident_id, case_id, referral_id, status, recipient, patient_name, timestamp, replacement_pending, transport_in_progress
        in db.execute(query)]


def stale_gps_alerts(db, user, current_time):
    from .telemetry import STALE_TELEMETRY_THRESHOLD_SECONDS

    delayed_before = current_time - timedelta(seconds=STALE_TELEMETRY_THRESHOLD_SECONDS)
    query = (
        select(Incident.id, Incident.case_id, Mission.id, Ambulance.registration, Mission.location_at, Mission.status)
        .join(Mission, Mission.incident_id == Incident.id)
        .join(Ambulance, Ambulance.id == Mission.ambulance_id)
        .where(
            Mission.status.in_(("en_route", "transporting")),
            Mission.telemetry_consent.is_(True),
            Mission.latitude.is_not(None),
            Mission.longitude.is_not(None),
            Mission.location_at < delayed_before,
            Incident.status.not_in(("closed", "resolved", "rejected", "duplicate")),
            or_(Incident.case_id.is_(None), ~Incident.case_id.startswith("DEMO-")),
        )
        .order_by(Mission.location_at, Mission.id)
        .limit(25)
    )
    if user.role != "admin":
        query = query.where(Incident.organization_id == user.organization_id)
    return [{
        "incident_id": incident_id,
        "case_id": case_id or incident_id[:8].upper(),
        "mission_id": mission_id,
        "kind": "gps_delayed",
        "recipient": registration,
        "waiting_since": last_fix.isoformat(),
        "transport_in_progress": status == "transporting",
    } for incident_id, case_id, mission_id, registration, last_fix, status in db.execute(query)]


@router.get("/operations/acknowledgements")
def overdue_acknowledgements(user=Depends(roles(*OPS)), db=Depends(get_db)):
    config = settings()
    current_time = now()
    crew_since = func.coalesce(Mission.dispatched_at, Mission.created_at)
    referral_since = func.coalesce(Referral.referred_at, Referral.created_at)
    crew = (
        select(Incident.id, Incident.case_id, crew_since.label("since"), Ambulance.registration)
        .join(Mission, Mission.incident_id == Incident.id)
        .join(Ambulance, Ambulance.id == Mission.ambulance_id)
        .where(
            Mission.status == "assigned",
            crew_since <= current_time - timedelta(minutes=config.crew_acknowledgement_minutes),
        )
    )
    hospital = (
        select(Incident.id, Incident.case_id, referral_since.label("since"), Hospital.name)
        .join(Referral, Referral.incident_id == Incident.id)
        .join(Capacity, Capacity.id == Referral.capacity_id)
        .join(Department, Department.id == Capacity.department_id)
        .join(Hospital, Hospital.id == Department.hospital_id)
        .where(
            Referral.status == "pending",
            Incident.status.not_in(("closed", "duplicate")),
            referral_since <= current_time - timedelta(minutes=config.referral_acknowledgement_minutes),
        )
    )
    alerts = hospital_reservation_alerts(db, user, current_time)
    alerts.extend(stale_gps_alerts(db, user, current_time))
    ownership_deadline = current_time - timedelta(minutes=config.dispatch_owner_acknowledgement_minutes)
    active_cases = (
        Incident.status.not_in(DISPATCH_TERMINAL_STATES),
        or_(Incident.case_id.is_(None), ~Incident.case_id.startswith("DEMO-")),
    )
    unclaimed = select(Incident.id, Incident.case_id, Incident.created_at.label("since"),
                       func.coalesce(Organization.name, "Intake desk")).outerjoin(Organization).where(
        *active_cases, Incident.dispatch_owner_id.is_(None), Incident.created_at <= ownership_deadline,
        Incident.intake_coverage.is_distinct_from("outside"),
    )
    last_verified = select(func.max(IncidentStatusHistory.created_at)).where(
        IncidentStatusHistory.incident_id == Incident.id, IncidentStatusHistory.new_status == "verified",
    ).scalar_subquery()
    waiting_for_crew_since = func.coalesce(last_verified, Incident.created_at)
    waiting_for_crew = select(Incident.id, Incident.case_id, waiting_for_crew_since.label("since"),
                              func.coalesce(User.name, "Dispatch desk")).outerjoin(
        User, User.id == Incident.dispatch_owner_id,
    ).where(
        *active_cases, Incident.status == "verified", Incident.category.in_(("medical", "road_collision")),
        Incident.intake_coverage.is_distinct_from("outside"),
        waiting_for_crew_since <= current_time - timedelta(minutes=config.crew_acknowledgement_minutes),
        ~select(Mission.id).where(
            Mission.incident_id == Incident.id, Mission.status.not_in(("cancelled", "completed")),
        ).exists(),
    )
    handoff = select(Incident.id, Incident.case_id, Incident.dispatch_transfer_since.label("since"), User.name).join(
        User, User.id == Incident.dispatch_transfer_id,
    ).where(*active_cases, Incident.dispatch_transfer_since <= ownership_deadline)
    # An assigned recipient sees the request immediately in addition to the desk's overdue queue.
    incoming = select(Incident.id, Incident.case_id, Incident.dispatch_transfer_since.label("since"), User.name).join(
        User, User.id == Incident.dispatch_owner_id,
    ).where(*active_cases, Incident.dispatch_transfer_id == user.id, Incident.dispatch_transfer_since > ownership_deadline)
    unavailable_owner = select(Incident.id, Incident.case_id, Incident.dispatch_owner_since.label("since"), User.name).join(
        User, User.id == Incident.dispatch_owner_id,
    ).outerjoin(Membership, Membership.user_id == User.id).where(*active_cases, or_(
        User.suspended.is_(True), User.verified.is_(False), Membership.id.is_(None),
        Membership.role_id.not_in(OPS), Membership.organization_id.is_distinct_from(Incident.organization_id),
    ))
    police = select(Incident.id, Incident.case_id, PoliceHandoff.created_at.label("since"),
                    func.coalesce(PoliceHandoff.payload["station"]["name"].as_string(), "Police control room")).join(
        PoliceHandoff, PoliceHandoff.incident_id == Incident.id,
    ).where(*active_cases, PoliceHandoff.acknowledgement_id.is_(None), or_(
        PoliceHandoff.status == "unconfirmed", PoliceHandoff.created_at <= ownership_deadline,
    ))
    latest_external_id = select(func.max(Event.id)).where(
        Event.incident_id == Incident.id, Event.kind == EXTERNAL_HANDOFF_EVENT,
    ).correlate(Incident).scalar_subquery()
    external_overdue = select(Incident.id, Incident.case_id, Event.created_at.label("since"),
                              Event.payload["provider"].as_string()).join(
        Event, Event.id == latest_external_id,
    ).where(
        *active_cases, Event.payload["state"].as_string().in_(("requested", "accepted")),
        Event.created_at <= current_time - timedelta(minutes=config.external_response_followup_minutes),
    )
    for kind, query in (
        ("external_response", external_overdue),
        ("owner", unclaimed), ("owner_unavailable", unavailable_owner), ("incoming_handoff", incoming),
        ("handoff", handoff), ("awaiting_crew", waiting_for_crew), ("crew", crew), ("hospital", hospital), ("police", police),
    ):
        if user.role != "admin" and kind == "owner":
            query = query.where(or_(Incident.organization_id == user.organization_id, Incident.organization_id.is_(None)))
        elif user.role != "admin":
            query = query.where(Incident.organization_id == user.organization_id)
        for incident_id, case_id, since, recipient in db.execute(query.order_by("since").limit(25)):
            alerts.append({
                "incident_id": incident_id,
                "case_id": case_id or incident_id[:8].upper(),
                "kind": kind,
                "recipient": recipient,
                "waiting_since": since.isoformat(),
            })
    return alerts


@router.get("/missions")
def missions(
    hospital_id: str | None = None,
    user=Depends(roles("operator", "admin", "responder", "analyst")),
    db=Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
):
    q = select(Mission).join(Incident)
    target_hosp = hospital_id or user.hospital_id
    if user.role == "responder":
        q = q.where(Mission.responder_id == user.id)
    elif user.role != "admin":
        q = q.where(Incident.organization_id == user.organization_id)
        if target_hosp:
            q = q.where(Incident.hospital_id == target_hosp)
    elif hospital_id:
        q = q.where(Incident.hospital_id == hospital_id)
    return [serialize_mission_details(db, m) for m in db.scalars(q.order_by(Mission.created_at.desc()).offset(offset).limit(limit))]


@router.get("/missions/{id}")
def get_mission(
    id: str,
    user=Depends(roles("operator", "admin", "responder", "analyst")),
    db=Depends(get_db),
):
    m = db.get(Mission, id)
    if not m:
        raise HTTPException(404, "Mission not found")
    if user.role == "responder" and m.responder_id != user.id:
        raise HTTPException(403, "Access forbidden to this mission")
    get_incident(db, m.incident_id, user)
    return serialize_mission_details(db, m)


def mission_progress_receipt(mission: Mission, receipt: MissionUpdateReceipt) -> dict:
    return {
        **serial(mission),
        "update_receipt": {
            **serial(receipt),
            "applied_at": receipt.applied_at.astimezone(timezone.utc).isoformat(),
        },
    }


@router.post("/missions/{id}/progress")
def progress(id: str, data: Progress, user=Depends(roles("responder", "operator", "admin")), db=Depends(get_db)):
    # Consistent lock order: incident, mission, referral, capacity.
    m = db.get(Mission, id)
    if not m or (user.role == "responder" and m.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    i = get_incident(db, m.incident_id, user, True)
    m = db.scalar(select(Mission).where(Mission.id == id).with_for_update().execution_options(populate_existing=True))
    order = ["assigned", "acknowledged", "en_route", "on_scene", "transporting", "handover", "completed"]
    if not m or (user.role == "responder" and m.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    update_id = str(data.client_update_id) if data.client_update_id else None
    receipt = None
    if update_id:
        if user.role != "responder":
            raise HTTPException(403, "Queued progress is only available to the assigned responder")
        receipt = db.get(MissionUpdateReceipt, (id, update_id))
        if receipt:
            if (receipt.responder_id != user.id or receipt.expected_status != data.expected_status
                    or receipt.applied_status != data.status):
                raise HTTPException(409, "This queued update ID belongs to a different progress update")
            return mission_progress_receipt(m, receipt)
    if data.expected_status is not None:
        if order.index(data.status) != order.index(data.expected_status) + 1:
            raise HTTPException(409, "Invalid mission transition")
        if not update_id and m.status == data.status:
            return serial(m)
        if m.status != data.expected_status:
            raise HTTPException(409, "Mission changed. Refresh before sending another update.")
    if m.status not in order or order.index(data.status) != order.index(m.status) + 1:
        raise HTTPException(409, "Invalid mission transition")
    if data.status in ("transporting", "handover", "completed"):
        referral_statuses = ("handed_over",) if data.status == "completed" else ("accepted", "arrived", "handed_over")
        expired_reservation = select(Reservation.id).where(
            Reservation.referral_id == Referral.id, Reservation.status == "reserved",
            Reservation.expires_at <= now(),
        ).exists()
        referral_valid = (Referral.status.in_(referral_statuses), ~expired_reservation)
        assigned = db.scalars(select(Patient).where(Patient.mission_id == m.id)).all()
        patient_ids = {patient.id for patient in assigned if patient.arrival_status != "no_transport_required"}
        if assigned and not patient_ids:
            raise HTTPException(409, "Complete this mission without transport")
        if patient_ids:
            covered = set(db.scalars(select(Patient.id).join(Referral, Patient.referral_id == Referral.id).where(
                Patient.id.in_(patient_ids), Referral.patient_id == Patient.id, *referral_valid,
            )))
            if covered != patient_ids:
                raise HTTPException(409, "Confirm the required hospital status for every patient assigned to this mission")
        elif not db.scalar(select(Referral.id).where(
            Referral.incident_id == i.id, Referral.patient_id.is_(None), *referral_valid,
        ).limit(1)):
            message = "Hospital must confirm patient handover first" if data.status == "completed" else "An active accepted hospital referral is required"
            raise HTTPException(409, message)
    m.status = data.status
    if data.status == "on_scene":
        m.arrived_at = now()
        rec = db.scalar(
            select(ETAPredictionRecord).where(
                ETAPredictionRecord.target_type == "mission",
                ETAPredictionRecord.target_id == m.id,
            )
        )
        if rec:
            rec.actual_arrived_at = m.arrived_at
            if m.dispatched_at:
                actual_dur = int((m.arrived_at - m.dispatched_at).total_seconds())
                rec.actual_duration_seconds = actual_dur
                if rec.predicted_duration_seconds is not None:
                    rec.error_seconds = actual_dur - rec.predicted_duration_seconds
    if data.status == "acknowledged":
        i.status = "active"
    if data.status == "handover":
        i.status = "handover"
    record(db, "mission." + data.status, i, user, note=data.note, mission_id=m.id)
    if update_id:
        receipt = MissionUpdateReceipt(
            mission_id=id, client_update_id=update_id, responder_id=user.id,
            expected_status=data.expected_status, applied_status=data.status,
        )
        db.add(receipt)
    db.commit()
    if receipt:
        return mission_progress_receipt(m, receipt)
    return serial(m)


@router.post("/missions/{id}/location")
def location(id: str, data: Location, user=Depends(roles("responder", "operator", "admin")), db=Depends(get_db)):
    m = db.scalar(select(Mission).where(Mission.id == id).with_for_update())
    if not m or (user.role == "responder" and m.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    get_incident(db, m.incident_id, user)
    if m.status in ("completed", "cancelled") or data.latitude is None:
        raise HTTPException(409, "An active mission and coordinates are required")
    from app.telemetry import TelemetryInput, ingest_mission_telemetry
    t_in = TelemetryInput(latitude=data.latitude, longitude=data.longitude)
    ingest_mission_telemetry(db, m, t_in, user)
    record(db, "mission.location", db.get(Incident, m.incident_id), user, mission_id=m.id, **data.model_dump())
    db.commit()
    return serialize_mission_details(db, m)


@router.post("/missions/{id}/telemetry")
def telemetry(
    id: str,
    data: dict,
    background_tasks: BackgroundTasks,
    user=Depends(roles("responder", "operator", "admin")),
    db=Depends(get_db),
):
    m = db.scalar(select(Mission).where(Mission.id == id).with_for_update())
    if not m or (user.role == "responder" and m.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    get_incident(db, m.incident_id, user)
    if m.status in ("completed", "cancelled"):
        raise HTTPException(409, "An active mission is required")
    from app.telemetry import TelemetryInput, ingest_mission_telemetry
    t_in = TelemetryInput(**data)
    res = ingest_mission_telemetry(db, m, t_in, user)
    if res["mission_status"] == "en_route" and t_in.consent is not False:
        from .routing.live_eta import refresh_live_route
        background_tasks.add_task(refresh_live_route, id)
    return res


@router.get("/missions/{id}/telemetry")
def get_telemetry_snapshot(
    id: str,
    user=Depends(roles("responder", "operator", "admin", "hospital", "analyst")),
    db=Depends(get_db),
):
    m = db.get(Mission, id)
    if not m or (user.role == "responder" and m.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    get_incident(db, m.incident_id, user)
    from app.telemetry import get_latest_mission_telemetry
    res = get_latest_mission_telemetry(db, id)
    if not res:
        raise HTTPException(404, "No telemetry available for this mission")
    return res


@router.get("/missions/{id}/trail")
def get_mission_breadcrumbs(
    id: str,
    user=Depends(roles("responder", "operator", "admin", "hospital", "analyst")),
    db=Depends(get_db),
):
    m = db.get(Mission, id)
    if not m or (user.role == "responder" and m.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    get_incident(db, m.incident_id, user)
    from app.telemetry import get_mission_trail
    return {"mission_id": id, "trail": get_mission_trail(db, id)}


@router.post("/missions/{id}/advance")
def advance_mission_step(
    id: str,
    user=Depends(roles("responder", "operator", "admin")),
    db=Depends(get_db),
):
    if not settings().demo_mode:
        raise HTTPException(404, "Simulation unavailable")
    m = db.scalar(select(Mission).where(Mission.id == id).with_for_update())
    if not m or (user.role == "responder" and m.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    get_incident(db, m.incident_id, user)
    
    i = db.get(Incident, m.incident_id)
    if not i or not (i.case_id or "").startswith("DEMO-") or m.status in ("completed", "cancelled"):
        raise HTTPException(404, "Active demonstration mission not found")

    polyline = []
    if m.decision_route_polyline:
        try:
            polyline = json.loads(m.decision_route_polyline)
        except Exception:
            polyline = []

    target_lat = i.latitude or 12.8828
    target_lng = i.longitude or 77.6757

    if len(polyline) < 2:
        curr_lat = m.latitude if m.latitude is not None else 12.9716
        curr_lng = m.longitude if m.longitude is not None else 77.5946
        new_lat = curr_lat + (target_lat - curr_lat) * 0.2
        new_lng = curr_lng + (target_lng - curr_lng) * 0.2
        m.latitude = round(new_lat, 6)
        m.longitude = round(new_lng, 6)
        m.location_at = now()
    else:
        curr_lat = m.latitude
        curr_lng = m.longitude
        
        closest_idx = 0
        if curr_lat is not None and curr_lng is not None:
            min_dist = float("inf")
            for idx, pt in enumerate(polyline):
                d = (pt[0] - curr_lat) ** 2 + (pt[1] - curr_lng) ** 2
                if d < min_dist:
                    min_dist = d
                    closest_idx = idx
            next_idx = min(len(polyline) - 1, closest_idx + 1)
        else:
            next_idx = 1
        
        m.latitude = polyline[next_idx][0]
        m.longitude = polyline[next_idx][1]
        m.location_at = now()
    
    if i.latitude is not None and i.longitude is not None:
        rem_dist = haversine(m.latitude, m.longitude, i.latitude, i.longitude) * 1000.0
        m.decision_distance_meters = round(rem_dist, 1)
        if rem_dist < 100:
            m.status = "on_scene"
            i.status = "active"

    from app.telemetry import TelemetryInput, ingest_mission_telemetry
    t_in = TelemetryInput(latitude=m.latitude, longitude=m.longitude)
    ingest_mission_telemetry(db, m, t_in, user)
    db.commit()
    return serialize_mission_details(db, m)


def haversine(lat1, lon1, lat2, lon2):
    if lat1 is None or lon1 is None or lat2 is None or lon2 is None:
        return 4.5
    R = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return round(R * c, 1)


@router.get("/hospital/profile")
def hospital_profile(hospital_id: str | None = None, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    target_id = hospital_id or user.hospital_id
    if target_id:
        h = db.get(Hospital, target_id)
    else:
        h = db.scalar(select(Hospital).where(Hospital.organization_id == user.organization_id))
    if h:
        scope(user, h.organization_id)
    if not h:
        return {"registered": False}
    depts = db.scalars(select(Department).where(Department.hospital_id == h.id).order_by(Department.name)).all()
    caps = db.execute(
        select(Capacity, Department.name)
        .join(Department)
        .where(Department.hospital_id == h.id)
        .order_by(Capacity.kind)
    ).all()
    history = db.scalars(
        select(CapacityHistory)
        .where(CapacityHistory.hospital_id == h.id)
        .order_by(CapacityHistory.created_at.desc())
        .limit(25)
    ).all()
    return {
        "registered": True,
        "hospital": {
            **serial(h),
            "departments": [serial(d) for d in depts],
            "capacities": [
                {
                    **serial(c),
                    "department": name,
                    **capacity_snapshot(c),
                }
                for c, name in caps
            ],
            "capacity_history": [serial(ch) for ch in history],
        },
    }


class HospitalEmergencyAccess(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, allow_inf_nan=False)
    entrance_latitude: float | None = Field(ge=-90, le=90)
    entrance_longitude: float | None = Field(ge=-180, le=180)
    ambulance_access_instructions: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def coordinate_pair(self):
        if (self.entrance_latitude is None) != (self.entrance_longitude is None):
            raise ValueError("Enter both entrance coordinates or leave both blank")
        return self


@router.put("/hospitals/{id}/emergency-access")
def update_hospital_emergency_access(
    id: str, data: HospitalEmergencyAccess, user=Depends(roles("hospital", "admin")), db=Depends(get_db),
):
    hospital = db.scalar(select(Hospital).where(Hospital.id == id).with_for_update())
    if not hospital or (user.role == "hospital" and user.hospital_id and user.hospital_id != id):
        raise HTTPException(404, "Hospital not found")
    scope(user, hospital.organization_id)
    if hospital.verification_status.lower() != "approved":
        raise HTTPException(409, "Approve the hospital profile before confirming emergency access")
    hospital.entrance_latitude = data.entrance_latitude
    hospital.entrance_longitude = data.entrance_longitude
    hospital.ambulance_access_instructions = data.ambulance_access_instructions or None
    hospital.emergency_access_verified_at = now()
    hospital.emergency_access_verified_by = user.id
    audit(db, "hospital.emergency_access_confirmed", hospital.id, user,
          entrance_recorded=data.entrance_latitude is not None)
    db.commit()
    return serial(hospital)


@router.post("/hospital/onboard")
def hospital_onboard(data: HospitalOnboard, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    h = db.scalar(select(Hospital).where(Hospital.organization_id == user.organization_id))
    if not h:
        h = Hospital(
            organization_id=user.organization_id,
            name=data.name.strip(),
            hospital_type=data.hospital_type,
            reg_identifier=data.reg_identifier,
            phone=data.phone,
            email=data.email,
            address=data.address.strip(),
            city=data.city.strip(),
            state=data.state.strip(),
            postal_code=data.postal_code,
            country=data.country,
            latitude=data.latitude,
            longitude=data.longitude,
            contact_person=data.contact_person,
            contact_designation=data.contact_designation,
            emergency_phone=data.emergency_phone,
            operating_status=data.operating_status,
            verification_status="Approved" if data.auto_approve else "Submitted",
            capabilities=data.capabilities,
            facilities=data.capabilities,
            last_capacity_update=datetime.now(timezone.utc),
        )
        db.add(h)
        db.flush()
    else:
        h.name = data.name.strip()
        h.hospital_type = data.hospital_type
        h.reg_identifier = data.reg_identifier
        h.phone = data.phone
        h.email = data.email
        h.address = data.address.strip()
        h.city = data.city.strip()
        h.state = data.state.strip()
        h.postal_code = data.postal_code
        h.country = data.country
        h.latitude = data.latitude
        h.longitude = data.longitude
        h.contact_person = data.contact_person
        h.contact_designation = data.contact_designation
        h.emergency_phone = data.emergency_phone
        h.operating_status = data.operating_status
        h.capabilities = data.capabilities
        h.facilities = data.capabilities
        h.last_capacity_update = datetime.now(timezone.utc)

    dept_map = {}
    for d in data.departments:
        dname = d.get("name", "").strip()
        if not dname:
            continue
        dept = db.scalar(select(Department).where(Department.hospital_id == h.id, Department.name == dname))
        if not dept:
            dept = Department(
                hospital_id=h.id,
                name=dname,
                dept_type=d.get("dept_type", "Clinical"),
                status=d.get("status", "Active"),
                contact_number=d.get("contact_number"),
                head_name=d.get("head_name"),
                operating_hours=d.get("operating_hours", "24/7"),
            )
            db.add(dept)
            db.flush()
        else:
            dept.dept_type = d.get("dept_type", dept.dept_type)
            dept.status = d.get("status", dept.status)
            dept.contact_number = d.get("contact_number", dept.contact_number)
            dept.head_name = d.get("head_name", dept.head_name)
            dept.operating_hours = d.get("operating_hours", dept.operating_hours)
        dept_map[dname] = dept

    if not dept_map:
        emerg = Department(hospital_id=h.id, name="Emergency & Trauma", dept_type="Emergency", status="Active", operating_hours="24/7")
        db.add(emerg)
        db.flush()
        dept_map["Emergency & Trauma"] = emerg

    default_dept = next(iter(dept_map.values()))

    confirmed_at = now()
    for c in data.capacities:
        target_dept = dept_map.get(c.department, default_dept)
        cap = db.scalar(select(Capacity).where(
            Capacity.department_id == target_dept.id, Capacity.kind == c.kind,
        ).with_for_update().execution_options(populate_existing=True))
        reserved = cap.reserved if cap else 0
        if c.occupied + reserved + c.out_of_service > c.total:
            raise HTTPException(409, "Capacity cannot be less than occupied, reserved, and out-of-service beds")
        previous = (cap.total, cap.occupied, cap.reserved) if cap else (0, 0, 0)
        if cap is None:
            cap = Capacity(department_id=target_dept.id, kind=c.kind, reserved=0)
            db.add(cap)
        cap.total, cap.occupied, cap.out_of_service = c.total, c.occupied, c.out_of_service
        cap.confirmed_at, cap.confirmed_by_id = confirmed_at, user.id
        db.flush()

        db.add(CapacityHistory(
            hospital_id=h.id, capacity_id=cap.id, previous_total=previous[0],
            previous_occupied=previous[1], previous_reserved=previous[2],
            new_total=c.total, new_occupied=c.occupied, new_reserved=reserved,
            updated_by_id=user.id, reason="Hospital profile capacity confirmation",
        ))

    record(db, "hospital.onboarded", user=user, event_scope=user.organization_id, hospital_id=h.id, name=h.name)
    db.commit()
    return {"registered": True, "hospital": serial(h)}


@router.get("/public/campus-access")
def campus_access():
    return settings().campus_access_points


DESK_DUTY_SECONDS = 90


def live_desk_organizations(current: datetime):
    live_session = select(Session.id).where(
        Session.family_id == OperatorDeskDuty.session_family_id, Session.user_id == OperatorDeskDuty.user_id,
        Session.revoked.is_(False), Session.expires_at > current,
    ).exists()
    return select(OperatorDeskDuty.organization_id).join(User, User.id == OperatorDeskDuty.user_id).join(
        Membership, Membership.user_id == User.id,
    ).where(
        OperatorDeskDuty.expires_at > current, User.verified.is_(True), User.suspended.is_(False),
        Membership.organization_id == OperatorDeskDuty.organization_id,
        Membership.role_id == "operator", live_session,
    )


def operator_duty_is_active(duty, user, current):
    return bool(duty and duty.user_id == user.id and duty.organization_id == user.organization_id
                and duty.expires_at > current and user.verified)


@router.get("/operations/desk-duty")
def get_operator_desk_duty(request: Request, response: Response, user=Depends(roles("operator")), db=Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    duty = db.get(OperatorDeskDuty, request.state.session_family_id)
    active = operator_duty_is_active(duty, user, now())
    return {"active": active, "expires_at": duty.expires_at if active else None}


class OperatorDeskDutyUpdate(BaseModel):
    action: Literal["start", "heartbeat", "stop"]


@router.post("/operations/desk-duty")
def update_operator_desk_duty(
    data: OperatorDeskDutyUpdate, request: Request, response: Response, user=Depends(roles("operator")), db=Depends(get_db),
):
    response.headers["Cache-Control"] = "no-store"
    if not user.verified or not user.organization_id:
        raise HTTPException(403, "A verified operator account and organization are required")
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    family_id = request.state.session_family_id
    duty = db.get(OperatorDeskDuty, family_id)
    current = now()
    active = operator_duty_is_active(duty, user, current)
    if data.action == "stop":
        if duty:
            db.delete(duty)
            audit(db, "operator.desk_duty_stopped", user.organization_id, user)
            db.commit()
        return {"active": False, "expires_at": None}
    if data.action == "heartbeat" and not active:
        raise HTTPException(409, "Desk check-in expired. Start duty again.")
    if duty is None:
        duty = OperatorDeskDuty(session_family_id=family_id)
        db.add(duty)
    duty.user_id = user.id
    duty.organization_id = user.organization_id
    duty.expires_at = current + timedelta(seconds=DESK_DUTY_SECONDS)
    if not active:
        audit(db, "operator.desk_duty_started", user.organization_id, user)
    expiry = duty.expires_at
    db.commit()
    return {"active": True, "expires_at": expiry}


def area_is_staffed(area: PilotServiceArea, current: datetime) -> bool:
    if not area.active or not area.staffed_from <= current < area.staffed_until:
        return False
    if not area.weekly_staffing:
        return True
    try:
        local = current.astimezone(ZoneInfo(area.staffing_timezone or ""))
    except (ValueError, ZoneInfoNotFoundError):
        return False
    weekday, clock = local.weekday(), local.strftime("%H:%M")
    for window in area.weekly_staffing:
        day, start, end = window["weekday"], window["start"], window["end"]
        if start < end and weekday == day and start <= clock < end:
            return True
        if start > end and ((weekday == day and clock >= start) or (weekday == (day + 1) % 7 and clock < end)):
            return True
    return False


def area_covers_incident(area, latitude, longitude, category, current):
    return (
        area is not None and area_is_staffed(area, current)
        and latitude is not None and longitude is not None
        and (category is None or category in (area.supported_categories or []))
        and distance(latitude, longitude, area.latitude, area.longitude) <= area.radius_km
    )


def require_pilot_dispatch_coverage(db, incident, organization_id):
    if not settings().pilot_dispatch_enforced:
        return
    if incident.status == "reported":
        raise HTTPException(409, "Verify the incident before pilot dispatch")
    area = db.scalar(select(PilotServiceArea).where(
        PilotServiceArea.organization_id == organization_id,
    ).with_for_update(read=True))
    current = now()
    if not area_covers_incident(area, incident.latitude, incident.longitude, incident.category, current):
        raise HTTPException(409, "The incident type and location must be covered by the organization's staffed pilot")
    approval = db.scalar(select(PilotOperatingApproval).where(
        PilotOperatingApproval.organization_id == organization_id,
        PilotOperatingApproval.active.is_(True),
        PilotOperatingApproval.approved_revision == area.approval_revision,
    ).with_for_update(read=True))
    if not approval:
        raise HTTPException(409, "The organization's current pilot configuration needs operating approval")
    if not db.scalar(live_desk_organizations(current).where(OperatorDeskDuty.organization_id == organization_id).limit(1)):
        raise HTTPException(409, "The organization needs a checked-in dispatch operator")


def staffed_coverage_areas(db, current):
    staffed = (select(PilotServiceArea, Organization.name)
        .join(Organization, Organization.id == PilotServiceArea.organization_id)
        .join(PilotOperatingApproval, PilotOperatingApproval.organization_id == PilotServiceArea.organization_id)
        .where(PilotOperatingApproval.active.is_(True),
               PilotOperatingApproval.approved_revision == PilotServiceArea.approval_revision,
               PilotServiceArea.active.is_(True), PilotServiceArea.staffed_from <= current,
               PilotServiceArea.staffed_until > current))
    if settings().pilot_dispatch_enforced:
        staffed = staffed.where(PilotServiceArea.organization_id.in_(live_desk_organizations(current)))
    return [(area, name) for area, name in db.execute(staffed) if area_is_staffed(area, current)]


def staffed_coverage_organizations(db, latitude: float, longitude: float, category: IncidentCategory | None = None):
    return sorted(name for area, name in staffed_coverage_areas(db, now())
                  if (category is None or category in (area.supported_categories or []))
                  and distance(latitude, longitude, area.latitude, area.longitude) <= area.radius_km)


def assess_intake_coverage(db, latitude: float | None, longitude: float | None, category: IncidentCategory):
    if latitude is None or longitude is None:
        return "location_unknown"
    return "covered" if staffed_coverage_organizations(db, latitude, longitude, category) else "outside"


def public_submission_coverage(db, latitude, longitude, category):
    from .public_intake import require_public_intake

    intake = require_public_intake(db)
    if intake == "report_only":
        return "outside"
    coverage = assess_intake_coverage(db, latitude, longitude, category)
    if intake != "workflow_demo" and uses_public_intake_gate():
        if coverage == "outside":
            raise HTTPException(409, "TERA has no confirmed staffed coverage for this location and emergency type. Call 112 for immediate help in India.")
        if coverage == "location_unknown" and (
            not settings().dispatch_intake_backup_email
            or not any(category in (area.supported_categories or []) for area, _ in staffed_coverage_areas(db, now()))
        ):
            raise HTTPException(409, "TERA cannot route this report without a confirmed incident location. Call 112 for immediate help in India.")
    return coverage


@router.get("/public/coverage")
def public_coverage(
    latitude: float = Query(ge=-90, le=90),
    longitude: float = Query(ge=-180, le=180),
    category: IncidentCategory | None = None,
    db=Depends(get_db),
):
    from .public_intake import public_intake_state

    if public_intake_state(db) != "open":
        return {"covered": False, "organizations": []}
    names = staffed_coverage_organizations(db, latitude, longitude, category)
    return {"covered": bool(names), "organizations": names}


@router.get("/public/hospitals")
def public_hospitals(db=Depends(get_db)):
    """Public list of active operational hospitals for citizen incident routing and bed visibility."""
    hosps = db.scalars(select(Hospital).where(Hospital.operating_status == "Operational").order_by(Hospital.name)).all()
    result = []
    for h in hosps:
        caps = db.execute(
            select(Capacity, Department.name).join(Department).where(Department.hospital_id == h.id)
        ).all()
        result.append(
            {
                "id": h.id,
                "name": h.name,
                "hospital_type": h.hospital_type,
                "phone": h.emergency_phone or h.phone,
                "emergency_phone": h.emergency_phone,
                "address": h.address,
                "city": h.city,
                "latitude": h.latitude,
                "longitude": h.longitude,
                "specialties": h.specialties or [],
                "capabilities": h.capabilities or [],
                "available_beds": sum(max(0, c.total - c.occupied - c.reserved - (c.out_of_service or 0)) for c, _ in caps),
            }
        )
    return result


@router.get("/hospitals")
def hospitals(
    user=Depends(roles(*STAFF)), db=Depends(get_db), offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100)
):
    q = select(Hospital)
    if user.role == "hospital":
        q = q.where(Hospital.organization_id == user.organization_id)
    result = []
    for h in db.scalars(q.order_by(Hospital.name).offset(offset).limit(limit)):
        caps = db.execute(
            select(Capacity, Department.name).join(Department).where(Department.hospital_id == h.id)
        ).all()
        result.append(
            {
                **serial(h),
                "capacities": [
                    {
                        **serial(c),
                        "department": name,
                        **capacity_snapshot(c),
                    }
                    for c, name in caps
                ],
            }
        )
    return result


@router.patch("/capacities/{id}")
def capacity(id: str, data: CapacityUpdate, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    c = db.scalar(select(Capacity).where(Capacity.id == id).with_for_update())
    if not c:
        raise HTTPException(404, "Capacity not found")
    h = db.get(Hospital, db.get(Department, c.department_id).hospital_id)
    if user.role == "hospital" and user.hospital_id and user.hospital_id != h.id:
        raise HTTPException(404, "Capacity not found")
    scope(user, h.organization_id)
    oos = data.out_of_service if data.out_of_service is not None else (c.out_of_service or 0)
    if data.occupied + c.reserved + oos > data.total:
        raise HTTPException(409, "Capacity cannot be less than occupied, reserved, and out-of-service beds")
    before = serial(c)
    prev_total, prev_occ, prev_res = c.total, c.occupied, c.reserved
    c.total = data.total
    c.occupied = data.occupied
    c.out_of_service = oos
    c.confirmed_at = h.last_capacity_update = now()
    c.confirmed_by_id = user.id
    db.add(
        CapacityHistory(
            hospital_id=h.id,
            capacity_id=c.id,
            previous_total=prev_total,
            previous_occupied=prev_occ,
            previous_reserved=prev_res,
            new_total=c.total,
            new_occupied=c.occupied,
            new_reserved=c.reserved,
            updated_by_id=user.id,
            reason=data.reason,
        )
    )
    record(
        db,
        "capacity.updated",
        user=user,
        event_scope=h.organization_id,
        id=c.id,
        before={k: before.get(k) for k in ("total", "occupied", "reserved", "out_of_service")},
        after=data.model_dump(),
        reason=data.reason,
    )
    db.commit()
    return {**serial(c), **capacity_snapshot(c)}


@router.get("/incidents/{id}/patients")
def get_patients(id: str, user=Depends(roles(*STAFF)), db=Depends(get_db)):
    i = get_incident(db, id, user)
    patients = db.scalars(scoped_patients(i.id, user)).all()
    missions = dict(db.execute(select(Mission.id, Mission.status).where(Mission.incident_id == i.id)).all())
    rows = [{**serial(patient), "mission_status": missions.get(patient.mission_id)} for patient in patients]
    if user.role not in OPS:
        for row in rows:
            row.pop("non_transport_reason", None)
            row.pop("non_transport_recorded_by_id", None)
    return rows


class NonTransportOutcome(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reason: str = Field(min_length=5, max_length=1000)


@router.post("/incidents/{id}/patients/{patient_id}/no-transport")
def record_non_transport_outcome(
    id: str, patient_id: str, data: NonTransportOutcome, user=Depends(roles(*OPS)), db=Depends(get_db),
):
    incident = get_incident(db, id, user, True)
    patient = db.scalar(select(Patient).where(Patient.id == patient_id, Patient.incident_id == incident.id).with_for_update())
    if not patient:
        raise HTTPException(404, "Patient not found")
    if patient.arrival_status == "no_transport_required" and patient.non_transport_reason == data.reason:
        return serial(patient)
    if incident.status in ("closed", "duplicate", "rejected", "resolved"):
        raise HTTPException(409, "This incident is no longer active")
    if patient.arrival_status in TERMINAL_PATIENT_OUTCOMES:
        raise HTTPException(409, "This patient already has a final outcome")
    mission = db.get(Mission, patient.mission_id) if patient.mission_id else None
    if not mission or mission.incident_id != incident.id or mission.status != "on_scene":
        raise HTTPException(409, "An assigned crew must confirm it is on scene before recording this outcome")
    if db.scalar(select(Referral.id).where(
        Referral.incident_id == incident.id,
        or_(Referral.patient_id == patient.id, Referral.patient_id.is_(None)),
        Referral.status.in_(("pending", "accepted", "arrived", "handed_over")),
    ).limit(1)):
        raise HTTPException(409, "Resolve the patient's hospital referral before recording a non-transport outcome")
    patient.arrival_status = "no_transport_required"
    patient.non_transport_reason = data.reason
    patient.non_transport_recorded_at = now()
    patient.non_transport_recorded_by_id = user.id
    record(db, "patient.non_transport_recorded", incident, user, patient_id=patient.id, mission_id=mission.id)
    db.commit()
    return serial(patient)


class NonTransportCorrection(NonTransportOutcome):
    expected_recorded_at: AwareDatetime


@router.post("/incidents/{id}/patients/{patient_id}/no-transport/correct")
def correct_non_transport_outcome(
    id: str, patient_id: str, data: NonTransportCorrection, user=Depends(roles("admin")), db=Depends(get_db),
):
    incident = get_incident(db, id, user, True)
    patient = db.scalar(select(Patient).where(
        Patient.id == patient_id, Patient.incident_id == incident.id,
    ).with_for_update())
    if not patient:
        raise HTTPException(404, "Patient not found")
    if patient.arrival_status != "no_transport_required" or patient.non_transport_recorded_at != data.expected_recorded_at:
        raise HTTPException(409, "Outcome changed. Refresh the incident before making a correction")
    mission = db.get(Mission, patient.mission_id) if patient.mission_id else None
    if (incident.status in ("closed", "resolved", "duplicate", "rejected") or not mission
            or mission.incident_id != incident.id or mission.status != "on_scene"):
        raise HTTPException(409, "Only an active on-scene mission supports this correction")

    referral = db.get(Referral, patient.referral_id) if patient.referral_id else None
    previous_referral_status = referral.status if referral and referral.patient_id == patient.id else None
    if previous_referral_status in ("accepted", "arrived", "handed_over"):
        raise HTTPException(409, "Review the patient's hospital referral before making this correction")

    restored_status = previous_referral_status or "pending"
    audit(db, "patient.non_transport_correction_details", patient.id, user=user,
          incident_id=incident.id, mission_id=mission.id, correction_reason=data.reason,
          original_reason=patient.non_transport_reason,
          original_recorded_at=patient.non_transport_recorded_at.isoformat(),
          original_recorded_by_id=patient.non_transport_recorded_by_id,
          restored_status=restored_status)
    patient.arrival_status = restored_status
    patient.non_transport_reason = None
    patient.non_transport_recorded_at = None
    patient.non_transport_recorded_by_id = None
    record(db, "patient.non_transport_corrected", incident, user, patient_id=patient.id, mission_id=mission.id)
    db.commit()
    return serial(patient)


@router.post("/missions/{id}/complete-without-transport")
def complete_without_transport(id: str, user=Depends(roles("responder", *OPS)), db=Depends(get_db)):
    mission = db.get(Mission, id)
    if not mission or (user.role == "responder" and mission.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    incident = get_incident(db, mission.incident_id, user, True)
    mission = db.scalar(select(Mission).where(Mission.id == id).with_for_update().execution_options(populate_existing=True))
    if not mission or (user.role == "responder" and mission.responder_id != user.id):
        raise HTTPException(404, "Mission not found")
    patients = db.scalars(select(Patient).where(Patient.mission_id == mission.id)).all()
    if not patients or any(
        patient.arrival_status != "no_transport_required" or patient.non_transport_recorded_at is None
        for patient in patients
    ):
        raise HTTPException(409, "Document non-transport outcomes for every patient on this mission first")
    if mission.status == "completed":
        return serial(mission)
    if mission.status != "on_scene":
        raise HTTPException(409, "Only an on-scene mission can complete without transport")
    mission.status = "completed"
    record(db, "mission.completed", incident, user, mission_id=mission.id, outcome="no_transport_required")
    db.commit()
    return serial(mission)


@router.post("/incidents/{id}/patients", status_code=201)
def add_patient(id: str, data: PatientCreate, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    p = Patient(
        incident_id=i.id,
        name=data.name.strip(),
        triage_priority=data.triage_priority,
        age=data.age,
        gender=data.gender,
        condition_summary=data.condition_summary,
        requested_department=data.requested_department,
        required_bed_category=data.required_bed_category,
        arrival_status="pending",
    )
    db.add(p)
    db.flush()
    record(db, "patient.registered", i, user, patient_id=p.id)
    db.commit()
    return serial(p)


def eligible_pilot_receiving_hospitals(organization_id: str | None):
    return select(PilotReceivingHospital.hospital_id).join(
        PilotServiceArea, PilotServiceArea.organization_id == PilotReceivingHospital.organization_id,
    ).join(PilotOperatingApproval, PilotOperatingApproval.organization_id == PilotServiceArea.organization_id).where(
        PilotReceivingHospital.organization_id == organization_id,
        PilotServiceArea.active.is_(True),
        PilotOperatingApproval.active.is_(True),
        PilotOperatingApproval.approved_revision == PilotServiceArea.approval_revision,
    )


@router.get("/incidents/{id}/hospital-recommendations")
def hospital_recommendations(id: str, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user)
    query = select(Hospital).where(
        func.lower(Hospital.operating_status) == "operational",
        func.lower(Hospital.verification_status) == "approved",
        Hospital.diversion_status.is_(False),
    )
    if settings().pilot_dispatch_enforced:
        query = query.where(Hospital.id.in_(eligible_pilot_receiving_hospitals(i.organization_id)))
    hosps = db.scalars(query.order_by(Hospital.name)).all()
    observed_at = now()

    recommendations = []
    category = (i.category or "").lower()

    required_caps = []
    if "road" in category or "trauma" in category or "collision" in category:
        required_caps = ["Trauma care", "Surgery", "Blood bank"]
    elif "cardiac" in category or "heart" in category:
        required_caps = ["Cardiac care", "ICU", "Ventilator"]
    elif "stroke" in category:
        required_caps = ["Stroke care", "ICU", "Neurology"]
    elif "burn" in category:
        required_caps = ["Burns treatment", "ICU"]
    elif "pediatric" in category or "child" in category:
        required_caps = ["Paediatric emergency care"]
    else:
        required_caps = ["Emergency trauma support", "ICU support"]

    for h in hosps:
        entrance = verified_emergency_entrance(h)
        latitude, longitude = entrance if entrance else (h.latitude, h.longitude)
        coordinates = i.latitude, i.longitude, latitude, longitude
        dist = haversine(*coordinates) if None not in coordinates else None
        caps = db.execute(
            select(Capacity, Department.name, Department.id)
            .join(Department)
            .where(Department.hospital_id == h.id, func.lower(Department.status) == "active")
        ).all()

        categories_available = []
        total_avail_beds = 0
        fresh_beds = 0
        for c, dept_name, dept_id in caps:
            snapshot = capacity_snapshot(c, observed_at)
            total_avail_beds += snapshot["available"]
            if snapshot["freshness"] == "fresh":
                fresh_beds += snapshot["available"]
            categories_available.append({
                "capacity_id": c.id,
                "department_id": dept_id,
                "department": dept_name,
                "kind": c.kind,
                **snapshot,
                "total": c.total,
                "occupied": c.occupied,
                "reserved": c.reserved,
                "out_of_service": c.out_of_service or 0,
            })

        hosp_caps = h.capabilities or h.facilities or []
        if isinstance(hosp_caps, str):
            hosp_caps = [hosp_caps]

        matched_caps = [c for c in required_caps if any(c.lower() in str(hc).lower() for hc in hosp_caps)]

        score = 100
        score -= min(50, dist * 2) if dist is not None else 50
        score += min(30, fresh_beds * 3)
        score += len(matched_caps) * 10

        recommendations.append((score, {
            "hospital_id": h.id,
            "name": h.name,
            "hospital_type": h.hospital_type or "General Hospital",
            "phone": h.phone or h.emergency_phone,
            "address": h.address,
            "city": h.city,
            "state": h.state,
            "distance_km": dist,
            "estimated_eta_minutes": None,
            "fresh_available_beds": fresh_beds,
            "capacity_needs_confirmation": not categories_available or any(
                item["freshness"] != "fresh" for item in categories_available
            ),
            "score": max(10, min(99, int(score))),
            "total_available_beds": total_avail_beds,
            "verification_status": h.verification_status or "Approved",
            "operating_status": h.operating_status or "Operational",
            "capabilities": hosp_caps,
            "matched_capabilities": matched_caps,
            "bed_options": categories_available,
        }))

    recommendations.sort(key=lambda item: (-item[0], -item[1]["fresh_available_beds"], item[1]["name"]))
    return [recommendation for _, recommendation in recommendations]


def hospital_for(db, r):
    cap = db.get(Capacity, r.capacity_id)
    if cap:
        dept = db.get(Department, cap.department_id)
        if dept:
            return db.get(Hospital, dept.hospital_id)
    return None


@router.post("/incidents/{id}/referrals", status_code=201)
def refer(id: str, data: ReferralCreate, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    if i.status not in ("dispatched", "active", "verified"):
        raise HTTPException(409, "Verify incident and dispatch a mission before requesting a referral")
    c = db.get(Capacity, data.capacity_id)
    if not c:
        raise HTTPException(404, "Capacity not found")

    patient = None
    if data.patient_id:
        patient = db.get(Patient, data.patient_id)
        if not patient or patient.incident_id != i.id:
            raise HTTPException(404, "Patient does not belong to this incident")
    if not patient:
        patient = db.scalar(select(Patient).where(Patient.incident_id == i.id).order_by(Patient.created_at))

    if patient:
        if patient.arrival_status in TERMINAL_PATIENT_OUTCOMES:
            raise HTTPException(409, "This patient already has a documented final outcome")
        dup = db.scalar(select(Referral).where(Referral.incident_id == i.id, Referral.patient_id == patient.id, Referral.status.in_(["pending", "accepted", "arrived"])))
        if dup:
            raise HTTPException(409, f"An active referral already exists for {patient.name}")
    else:
        dup = db.scalar(select(Referral).where(Referral.incident_id == i.id, Referral.status.in_(["pending", "accepted", "arrived"])))
        if dup:
            raise HTTPException(409, "An active referral already exists for this incident")

    dept = db.get(Department, c.department_id)
    h = db.get(Hospital, dept.hospital_id) if dept else None
    if not h or h.diversion_status:
        raise HTTPException(409, "Hospital is unavailable for new referrals")
    if settings().pilot_dispatch_enforced:
        if h.verification_status.lower() != "approved" or h.operating_status.lower() != "operational":
            raise HTTPException(409, "Hospital is unavailable for new referrals")
        partner = db.scalar(eligible_pilot_receiving_hospitals(i.organization_id).where(
            PilotReceivingHospital.hospital_id == h.id,
        ).with_for_update(read=True, of=(PilotServiceArea, PilotOperatingApproval)))
        if not partner:
            raise HTTPException(409, "Select an approved receiving hospital for this pilot organization")
    r = Referral(
        incident_id=i.id,
        capacity_id=data.capacity_id,
        patient_id=patient.id if patient else None,
        priority=data.priority or "immediate",
        eta_minutes=data.eta_minutes,
        notes=data.notes,
        status="pending",
    )
    r.referred_at = now()

    # Calculate route from incident/mission to hospital
    ref_origin = None
    if patient:
        active_m = db.get(Mission, patient.mission_id) if patient.mission_id else None
    else:
        active_m = db.scalar(
            select(Mission).where(Mission.incident_id == i.id).order_by(Mission.created_at.desc()).limit(1)
        )
    if active_m and active_m.latitude is not None and active_m.longitude is not None:
        ref_origin = (float(active_m.latitude), float(active_m.longitude))
    elif i.latitude is not None and i.longitude is not None:
        ref_origin = (float(i.latitude), float(i.longitude))

    ref_dest = verified_emergency_entrance(h)
    if ref_dest is None and h.latitude is not None and h.longitude is not None:
        ref_dest = (float(h.latitude), float(h.longitude))

    if ref_origin and ref_dest:
        try:
            route_res = asyncio.run(RoutingService().get_directions(ref_origin, ref_dest))
            r.decision_eta_seconds = int(route_res.duration_seconds) if route_res.duration_seconds is not None else None
            r.decision_distance_meters = float(route_res.distance_meters)
            r.decision_route_polyline = json.dumps(route_res.polyline)
            r.decision_routing_provider = route_res.provider
            if route_res.duration_seconds is not None:
                r.eta_minutes = max(1, round(route_res.duration_seconds / 60))
        except Exception:
            pass

    db.add(r)
    db.flush()

    if ref_origin and ref_dest and r.decision_distance_meters is not None:
        eta_rec = ETAPredictionRecord(
            target_type="referral",
            target_id=r.id,
            incident_id=i.id,
            provider=r.decision_routing_provider or "straight_line",
            origin_lat=ref_origin[0],
            origin_lng=ref_origin[1],
            dest_lat=ref_dest[0],
            dest_lng=ref_dest[1],
            predicted_duration_seconds=r.decision_eta_seconds,
            predicted_distance_meters=r.decision_distance_meters,
            straight_line=bool(r.decision_eta_seconds is None),
            predicted_at=r.referred_at or now(),
        )
        db.add(eta_rec)

    if patient and h:
        patient.assigned_hospital_id = h.id
        patient.referral_id = r.id
        patient.arrival_status = "pending"
    record(db, "referral.requested", i, user, referral_id=r.id, hospital_name=h.name if h else "", patient_name=patient.name if patient else "Primary Patient")
    db.commit()
    return serial(r)


@router.get("/referrals")
def referrals(
    hospital_id: str | None = None,
    user=Depends(roles("hospital", "operator", "admin", "analyst", "responder")),
    db=Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
):
    q = select(Referral).join(Incident)
    if user.role in ("hospital", "responder"):
        q = scoped_referrals(q, user, hospital_id)
    else:
        if user.role != "admin":
            q = q.where(Incident.organization_id == user.organization_id)
        if hospital_id:
            q = q.join(Capacity).join(Department).where(Department.hospital_id == hospital_id)

    refs = db.scalars(q.order_by(Referral.created_at.desc()).offset(offset).limit(limit)).all()
    out = []
    for r in refs:
        inc = db.get(Incident, r.incident_id)
        cap = db.get(Capacity, r.capacity_id)
        dept = db.get(Department, cap.department_id) if cap else None
        hosp = db.get(Hospital, dept.hospital_id) if dept else None
        pat = db.get(Patient, r.patient_id) if r.patient_id else None
        if pat:
            mission = db.get(Mission, pat.mission_id) if pat.mission_id else None
        else:
            mission = db.scalar(
                select(Mission).where(Mission.incident_id == r.incident_id).order_by(Mission.created_at.desc()).limit(1)
            )

        polyline = []
        if r.decision_route_polyline:
            try:
                polyline = json.loads(r.decision_route_polyline)
            except Exception:
                polyline = []

        eta_lbl = (
            f"{max(1, round(r.decision_eta_seconds / 60))} mins"
            if r.decision_eta_seconds is not None
            else (
                f"ETA unavailable ({round(r.decision_distance_meters / 1000.0, 1)} km straight line)"
                if r.decision_distance_meters is not None
                else "ETA unavailable"
            )
        )

        reservation = db.scalar(select(Reservation).where(Reservation.referral_id == r.id))
        out.append({
            **serial(r),
            "reservation_expires_at": reservation.expires_at if reservation else None,
            "reservation_deadline_passed": bool(reservation and reservation.expires_at and reservation.expires_at <= now()),

            "incident_case_id": inc.case_id if inc else "N/A",
            "incident_category": inc.category if inc else "General Emergency",
            "incident_priority": inc.priority if inc else "high",
            "incident_location": inc.address or inc.city or "Dispatched Location",
            "patient_name": pat.name if pat else "Primary Emergency Patient",
            "patient_triage": pat.triage_priority if pat else (r.priority or "immediate"),
            "patient_condition": pat.condition_summary if pat else (getattr(inc, "description", "") or "Emergency arrival"),
            "department_name": dept.name if dept else "Emergency",
            "bed_kind": cap.kind if cap else "Emergency Bed",
            "hospital_name": hosp.name if hosp else "Receiving Hospital",
            "available_in_category": max(0, cap.total - cap.occupied - cap.reserved - (cap.out_of_service or 0)) if cap else 0,
            "mission_status": mission.status if mission else "dispatched",
            "eta_minutes": r.eta_minutes,
            "crew_location_at": mission.location_at.isoformat() if mission and mission.location_at else None,
            "decision_eta_seconds": r.decision_eta_seconds,
            "decision_distance_meters": r.decision_distance_meters,
            "decision_route_polyline": polyline,
            "decision_routing_provider": r.decision_routing_provider,
            "referred_at": r.referred_at.isoformat() if r.referred_at else None,
            "arrived_at": r.arrived_at.isoformat() if r.arrived_at else None,
            "eta_label": eta_lbl,
        })
    return out


def lock_referral(db, id, user=None, *, skip_locked=False):
    initial = db.get(Referral, id)
    if not initial:
        if skip_locked:
            return None, None, None
        raise HTTPException(404, "Referral not found")
    hospital = hospital_for(db, initial)
    if user:
        if not hospital or (user.role == "hospital" and user.hospital_id and user.hospital_id != hospital.id):
            raise HTTPException(404, "Referral not found")
        scope(user, hospital.organization_id)
    incident = db.scalar(select(Incident).where(Incident.id == initial.incident_id)
                         .with_for_update(skip_locked=skip_locked))
    if incident is None and skip_locked:
        return None, None, None
    referral = db.scalar(select(Referral).where(Referral.id == id)
                         .with_for_update().execution_options(populate_existing=True))
    return referral, incident, hospital


def reservation_for(db, referral):
    return db.scalar(select(Reservation).where(Reservation.referral_id == referral.id)
                     .with_for_update().execution_options(populate_existing=True))


def record_capacity_transition(db, hospital, capacity, before, reason, user=None):
    db.add(CapacityHistory(
        hospital_id=hospital.id, capacity_id=capacity.id, previous_total=capacity.total,
        new_total=capacity.total, previous_occupied=before[0], previous_reserved=before[1],
        new_occupied=capacity.occupied, new_reserved=capacity.reserved,
        updated_by_id=user.id if user else None, reason=reason,
    ))


def release_referral_reservation(db, referral, incident, hospital, status, *, user=None, reason=None):
    if referral.status != "accepted":
        return False
    capacity = db.scalar(select(Capacity).where(Capacity.id == referral.capacity_id).with_for_update())
    reservation = reservation_for(db, referral)
    if not hospital or not capacity or not reservation or reservation.status != "reserved" or capacity.reserved < 1:
        return False
    current = now()
    if status == "expired" and (not reservation.expires_at or reservation.expires_at > current):
        return False

    before = (capacity.occupied, capacity.reserved)
    capacity.reserved -= 1
    reservation.status = status
    reservation.released_at = current
    referral.status = status
    if reason:
        referral.reason = reason
    if referral.patient_id:
        patient = db.get(Patient, referral.patient_id)
        if patient and patient.referral_id == referral.id:
            patient.arrival_status = status
    record_capacity_transition(db, hospital, capacity, before, "Reservation " + status, user)
    record(db, "referral.reservation_" + status, incident, user, referral_id=referral.id)
    return True


class ReservationChange(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reason: str = Field(min_length=3, max_length=255)


@router.post("/referrals/{id}/reservation/renew")
def renew_reservation(id: str, data: ReservationChange, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    referral, incident, hospital = lock_referral(db, id, user)
    reservation = reservation_for(db, referral)
    if referral.status != "accepted" or not reservation or reservation.status != "reserved":
        raise HTTPException(409, "An accepted referral with a reserved bed is required")
    deadline = now() + timedelta(minutes=settings().hospital_reservation_minutes)
    reservation.expires_at = max(reservation.expires_at or deadline, deadline)
    record(db, "referral.reservation_renewed", incident, user, referral_id=id, reason=data.reason)
    db.commit()
    return {"status": reservation.status, "expires_at": reservation.expires_at}


@router.post("/referrals/{id}/reservation/cancel")
def cancel_reservation(id: str, data: ReservationChange, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    referral, incident, hospital = lock_referral(db, id, user)
    if not release_referral_reservation(db, referral, incident, hospital, "cancelled", user=user, reason=data.reason):
        raise HTTPException(409, "Only an accepted referral with a reserved bed can be cancelled")
    db.commit()
    return serial(referral)


def require_unexpired_bed(db, referral):
    reservation = reservation_for(db, referral)
    if not reservation or reservation.status != "reserved":
        raise HTTPException(409, "A reserved bed is required")
    if reservation.expires_at and reservation.expires_at <= now():
        raise HTTPException(409, "The reservation deadline has passed. Confirm capacity before continuing.")
    return reservation


@router.post("/referrals/{id}/decision")
def decide(id: str, data: Decision, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    r, incident, h = lock_referral(db, id, user)
    if r.status != "pending":
        raise HTTPException(409, "Referral already reviewed")
    if data.accept:
        if not h or h.diversion_status:
            raise HTTPException(409, "Hospital is unavailable for new referrals")
        c = db.scalar(select(Capacity).where(Capacity.id == r.capacity_id).with_for_update())
        avail = c.total - c.occupied - c.reserved - (c.out_of_service or 0)
        if avail < 1:
            raise HTTPException(409, "No verified capacity available in this category")
        before = (c.occupied, c.reserved)
        c.reserved += 1
        db.add(Reservation(referral_id=r.id, capacity_id=c.id,
                           expires_at=now() + timedelta(minutes=settings().hospital_reservation_minutes)))
        record_capacity_transition(db, h, c, before, "Reservation accepted", user)
        r.status = "accepted"
        if r.patient_id:
            pat = db.get(Patient, r.patient_id)
            if pat:
                pat.arrival_status = "accepted"
    else:
        r.status = "rejected"
        if r.patient_id:
            pat = db.get(Patient, r.patient_id)
            if pat:
                pat.arrival_status = "rejected"
    r.reason = data.reason
    record(db, "referral." + r.status, incident, user, referral_id=r.id, reason=data.reason)
    db.commit()
    return serial(r)


@router.post("/referrals/{id}/arrival")
def arrival(id: str, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    r, incident, _ = lock_referral(db, id, user)
    if r.status != "accepted":
        raise HTTPException(409, "Referral must be accepted before recording arrival")
    reservation = require_unexpired_bed(db, r)
    reservation.expires_at = None
    r.status = "arrived"
    r.arrived_at = now()
    if r.patient_id:
        pat = db.get(Patient, r.patient_id)
        if pat:
            pat.arrival_status = "arrived"

    rec = db.scalar(
        select(ETAPredictionRecord).where(
            ETAPredictionRecord.target_type == "referral",
            ETAPredictionRecord.target_id == r.id,
        )
    )
    if rec:
        rec.actual_arrived_at = r.arrived_at
        if r.referred_at:
            actual_dur = int((r.arrived_at - r.referred_at).total_seconds())
            rec.actual_duration_seconds = actual_dur
            if rec.predicted_duration_seconds is not None:
                rec.error_seconds = actual_dur - rec.predicted_duration_seconds

    record(db, "referral.arrived", incident, user, referral_id=r.id)
    db.commit()
    return serial(r)


@router.post("/referrals/{id}/handover")
def handover(id: str, user=Depends(roles("hospital", "admin")), db=Depends(get_db)):
    r, i, hospital = lock_referral(db, id, user)
    if r.status not in ("accepted", "arrived"):
        raise HTTPException(409, "Referral must be accepted or arrived before handover")
    c = db.scalar(select(Capacity).where(Capacity.id == r.capacity_id).with_for_update())
    reservation = require_unexpired_bed(db, r)
    if c.reserved < 1:
        raise HTTPException(409, "Reserved capacity cannot be reconciled")
    before = (c.occupied, c.reserved)
    c.reserved -= 1
    c.occupied += 1
    reservation.status = "occupied"
    reservation.expires_at = None
    record_capacity_transition(db, hospital, c, before, "Reservation converted to occupancy", user)
    r.status = "handed_over"
    if r.patient_id:
        pat = db.get(Patient, r.patient_id)
        if pat:
            pat.arrival_status = "handed_over"
    record(db, "referral.handed_over", i, user, referral_id=r.id)
    db.commit()
    return serial(r)


@router.post("/admin/hospitals/{id}/verify")
def verify_hospital(id: str, action: str = Query(...), reason: str | None = None, user=Depends(roles("admin")), db=Depends(get_db)):
    h = db.scalar(select(Hospital).where(Hospital.id == id).with_for_update())
    if not h:
        raise HTTPException(404, "Hospital not found")
    if action == "approve":
        h.verification_status = "Approved"
        h.rejection_reason = None
    elif action == "reject":
        h.verification_status = "Rejected"
        h.rejection_reason = reason or "Information could not be verified"
    elif action == "suspend":
        h.verification_status = "Suspended"
        h.operating_status = "Suspended"
        h.rejection_reason = reason or "Temporarily suspended by administrator"
    db.commit()
    return serial(h)


@router.post("/incidents/{id}/close")
def close(id: str, data: Note, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user, True)
    require_incident_ready_to_close(db, i, user, data.text)
    i.status = "closed"
    record(db, "incident.closed", i, user, note=data.text)
    db.commit()
    return serial(i)


def distance(a, b, c, d):
    p = math.pi / 180
    return (
        6371
        * 2
        * math.asin(
            min(
                1,
                math.sqrt(
                    math.sin((c - a) * p / 2) ** 2 + math.cos(a * p) * math.cos(c * p) * math.sin((d - b) * p / 2) ** 2
                ),
            )
        )
    )


@router.get("/incidents/{id}/suggestions")
def suggestions(id: str, user=Depends(roles(*OPS)), db=Depends(get_db)):
    i = get_incident(db, id, user)
    duplicates = []
    nearby = []
    if i.latitude is not None:
        for other in db.scalars(
            select(Incident).where(
                Incident.id != id,
                Incident.category == i.category,
                Incident.created_at > now() - timedelta(hours=2),
                Incident.status.notin_(["closed", "duplicate"]),
                or_(Incident.organization_id == user.organization_id, Incident.organization_id.is_(None)),
            )
        ):
            if other.latitude is not None:
                km = distance(i.latitude, i.longitude, other.latitude, other.longitude)
                if km < 1:
                    duplicates.append(
                        {
                            "id": other.id,
                            "distance_km": round(km, 2),
                            "reason": "Same category, within 1 km, reported within 2 hours",
                        }
                    )
        for h in db.scalars(select(Hospital).where(Hospital.latitude.is_not(None))):
            available = (
                db.scalar(
                    select(func.sum(Capacity.total - Capacity.occupied - Capacity.reserved - Capacity.out_of_service))
                    .join(Department)
                    .where(Department.hospital_id == h.id)
                )
                or 0
            )
            if available > 0:
                nearby.append(
                    {
                        "id": h.id,
                        "name": h.name,
                        "distance_km": round(distance(i.latitude, i.longitude, h.latitude, h.longitude), 2),
                        "available_beds": available,
                        "reason": "Straight-line distance and recorded capacity; suitability requires operator confirmation",
                    }
                )
    return {
        "possible_duplicates": duplicates,
        "hospitals": sorted(nearby, key=lambda h: h["distance_km"]),
        "delay_alert": i.status in ("reported", "verified") and i.created_at < now() - timedelta(minutes=10),
        "note": "Decision support only. No GPS estimates or medical decisions are generated.",
    }


@router.get("/dispatch/recommendations/{incident_id}")
async def get_dispatch_recommendations(
    incident_id: str,
    user=Depends(roles("operator", "admin", "analyst")),
    db=Depends(get_db),
):
    inc = get_incident(db, incident_id, user)
    organization_id = inc.organization_id or user.organization_id
    ambulances = db.scalars(select(Ambulance).where(
        Ambulance.active.is_(True), Ambulance.organization_id == organization_id,
    )).all()
    crews = dispatch_candidate_crews(db, ambulances)
    available_ambs = [vehicle for vehicle in ambulances if vehicle.id in crews]

    from app.dispatch_intelligence import rank_ambulances_for_incident, rank_hospitals_for_incident
    ranked_ambs = await rank_ambulances_for_incident(db, inc, available_ambs, candidate_crews=crews)
    ranked_hospitals = await rank_hospitals_for_incident(db, inc, limit=5)

    return {
        "incident_id": inc.id,
        "case_id": inc.case_id,
        "priority": inc.priority,
        "category": inc.category,
        "top_ambulances": ranked_ambs[:3],
        "all_ranked_ambulances": ranked_ambs,
        "top_hospitals": ranked_hospitals[:3],
        "all_ranked_hospitals": ranked_hospitals,
    }


@router.get("/dispatch/weights")
def get_weights(
    user=Depends(roles("operator", "admin")),
    db=Depends(get_db),
):
    from app.dispatch_intelligence import get_active_weights
    w = get_active_weights(db, user.organization_id if user.role != "admin" else None)
    return serial(w)


class WeightsUpdate(BaseModel):
    eta_weight: float = Field(ge=0.0, le=1.0)
    capability_weight: float = Field(ge=0.0, le=1.0)
    readiness_weight: float = Field(ge=0.0, le=1.0)
    workload_fairness_weight: float = Field(ge=0.0, le=1.0)


@router.patch("/dispatch/weights")
def update_weights(
    data: WeightsUpdate,
    user=Depends(roles("admin")),
    db=Depends(get_db),
):
    from app.models import DispatchRankingWeights
    total = data.eta_weight + data.capability_weight + data.readiness_weight + data.workload_fairness_weight
    if abs(total - 1.0) > 0.05:
        raise HTTPException(422, "Scoring weights must sum to approximately 1.0 (100%)")
    w = db.scalar(select(DispatchRankingWeights).where(DispatchRankingWeights.organization_id.is_(None)))
    if not w:
        w = DispatchRankingWeights(**data.model_dump(), updated_by_id=user.id)
        db.add(w)
    else:
        w.eta_weight = data.eta_weight
        w.capability_weight = data.capability_weight
        w.readiness_weight = data.readiness_weight
        w.workload_fairness_weight = data.workload_fairness_weight
        w.updated_by_id = user.id
        w.updated_at = now()
    audit(db, "dispatch.weights_updated", w.id, user, **data.model_dump())
    db.commit()
    return serial(w)


class HospitalStatusUpdate(BaseModel):
    diversion_status: bool | None = None
    specialties: list[str] | None = None
    operating_hours: str | None = None


@router.patch("/hospitals/{id}/status")
def update_hospital_status(
    id: str,
    data: HospitalStatusUpdate,
    user=Depends(roles("hospital", "admin", "operator")),
    db=Depends(get_db),
):
    h = db.get(Hospital, id)
    if not h:
        raise HTTPException(404, "Hospital not found")
    scope(user, h.organization_id)
    if data.diversion_status is not None:
        h.diversion_status = data.diversion_status
    if data.specialties is not None:
        h.specialties = data.specialties
    if data.operating_hours is not None:
        h.operating_hours = data.operating_hours
    audit(db, "hospital.status_updated", h.id, user, diversion_status=h.diversion_status)
    db.commit()
    return serial(h)


# ==========================================
# PHASE 4: Workflow Gaps & Edge Cases
# ==========================================

class MissionCancelRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    reason: str = Field(min_length=3, max_length=500)
    notes: str | None = Field(default=None, max_length=1000)


@router.post("/missions/{id}/cancel")
def cancel_mission(
    id: str,
    data: MissionCancelRequest,
    user=Depends(roles("operator", "admin", "responder")),
    db=Depends(get_db),
):
    m = db.get(Mission, id)
    if not m:
        raise HTTPException(404, "Mission not found")
    inc = get_incident(db, m.incident_id, user, True)
    m = db.scalar(select(Mission).where(Mission.id == id).with_for_update().execution_options(populate_existing=True))
    if user.role == "responder":
        if m.responder_id != user.id:
            raise HTTPException(404, "Mission not found")
        if m.status != "assigned":
            raise HTTPException(409, "Only an unacknowledged assignment can be declined. Contact dispatch for an active mission.")
    if m.status in ("completed", "cancelled"):
        raise HTTPException(409, f"Mission cannot be cancelled in state '{m.status}'")

    m.status = "cancelled"
    m.cancel_reason = data.reason
    m.cancelled_at = now()

    other_active = db.scalar(
        select(func.count(Mission.id)).where(
            Mission.incident_id == inc.id,
            Mission.id != m.id,
            ~Mission.status.in_(["completed", "cancelled"]),
        )
    )
    if not other_active:
        prev_status = inc.status
        inc.status = "verified"
        db.add(IncidentStatusHistory(
            incident_id=inc.id,
            previous_status=prev_status,
            new_status="verified",
            actor_id=user.id,
            notes=f"Mission {m.id} cancelled: {data.reason}",
        ))
    record(db, "mission.cancelled", inc, user, mission_id=m.id, declined_by_responder=user.role == "responder")

    if user.role != "responder":
        enqueue_mission_notification(db, m, "cancelled")
    audit(db, "mission.cancelled", m.id, user, reason=data.reason, notes=data.notes)
    db.commit()

    from app.telemetry import publish_realtime_event
    publish_realtime_event("channel:events", {
        "type": "mission.cancelled",
        "mission_id": m.id,
        "incident_id": m.incident_id,
        "reason": data.reason,
    })
    return {"message": "Mission cancelled successfully", "status": m.status, "incident_status": inc.status if inc else None}


class MissionReassignRequest(BaseModel):
    new_ambulance_id: str
    new_responder_id: str
    reason: str
    notes: str | None = None


@router.post("/missions/{id}/reassign")
def reassign_mission(
    id: str,
    data: MissionReassignRequest,
    user=Depends(roles("operator", "admin")),
    db=Depends(get_db),
):
    old_m = db.get(Mission, id)
    if not old_m:
        raise HTTPException(404, "Mission not found")
    inc = get_incident(db, old_m.incident_id, user, True)
    old_m = db.scalar(select(Mission).where(Mission.id == id).with_for_update().execution_options(populate_existing=True))
    if old_m.status in ("completed", "cancelled"):
        raise HTTPException(409, f"Mission cannot be reassigned in state '{old_m.status}'")

    new_amb = db.scalar(select(Ambulance).where(Ambulance.id == data.new_ambulance_id).with_for_update())
    new_resp = db.scalar(select(User).where(User.id == data.new_responder_id).with_for_update())
    if not new_amb or not new_amb.active or not new_resp or new_resp.role != "responder" or new_resp.suspended or not new_resp.verified:
        raise HTTPException(422, "Select an active ambulance and verified responder")
    if new_amb.organization_id != inc.organization_id or new_resp.organization_id != inc.organization_id:
        raise HTTPException(404, "Resource not found in incident organization")

    require_pilot_dispatch_coverage(db, inc, inc.organization_id)

    active_conflict = db.scalar(
        select(Mission.id).where(
            ~Mission.status.in_(["completed", "cancelled"]),
            or_(Mission.ambulance_id == new_amb.id, Mission.responder_id == new_resp.id),
        )
    )
    if active_conflict:
        raise HTTPException(409, "A selected resource is already assigned to another active mission")

    check_shift_assignment(db, new_amb, new_resp)
    old_m.status = "cancelled"
    old_m.cancel_reason = f"Reassigned: {data.reason}"
    old_m.cancelled_at = now()

    new_m = Mission(
        incident_id=inc.id,
        ambulance_id=new_amb.id,
        responder_id=new_resp.id,
        override_reason=f"Reassigned from mission {old_m.id}: {data.reason}",
    )
    new_m.dispatched_at = now()

    origin = None
    last_loc = db.execute(
        select(Mission.latitude, Mission.longitude)
        .where(Mission.ambulance_id == new_amb.id, Mission.latitude.isnot(None), Mission.longitude.isnot(None))
        .order_by(Mission.location_at.desc().nullslast(), Mission.created_at.desc())
    ).first()
    if last_loc and last_loc[0] is not None and last_loc[1] is not None:
        origin = (float(last_loc[0]), float(last_loc[1]))
    else:
        hosp_loc = db.execute(
            select(Hospital.latitude, Hospital.longitude)
            .where(Hospital.organization_id == inc.organization_id, Hospital.latitude.isnot(None), Hospital.longitude.isnot(None))
            .order_by(Hospital.created_at)
        ).first()
        if hosp_loc and hosp_loc[0] is not None and hosp_loc[1] is not None:
            origin = (float(hosp_loc[0]), float(hosp_loc[1]))

    dest = (float(inc.latitude), float(inc.longitude)) if inc.latitude is not None and inc.longitude is not None else None
    if origin and dest:
        try:
            from app.routing.service import RoutingService
            route_res = asyncio.run(RoutingService().get_directions(origin, dest))
            new_m.decision_eta_seconds = int(route_res.duration_seconds) if route_res.duration_seconds is not None else None
            new_m.decision_distance_meters = float(route_res.distance_meters)
            new_m.decision_route_polyline = json.dumps(route_res.polyline)
            new_m.decision_routing_provider = route_res.provider
        except Exception:
            pass

    assigned_patients = db.scalars(select(Patient).where(Patient.mission_id == old_m.id).with_for_update()).all()
    patients = [patient for patient in assigned_patients if patient.arrival_status not in TERMINAL_PATIENT_OUTCOMES]
    if assigned_patients and not patients:
        raise HTTPException(409, "Complete the existing mission because its patients already have outcomes")
    if len(patients) > new_amb.patient_capacity:
        raise HTTPException(409, "Replacement ambulance does not have enough patient capacity")
    db.add(new_m)
    db.flush()
    for patient in patients:
        patient.mission_id = new_m.id
    enqueue_mission_notification(db, old_m, "reassigned")
    enqueue_mission_notification(db, new_m, "replacement_assignment")
    record(db, "mission.reassigned", inc, user, old_mission_id=old_m.id, new_mission_id=new_m.id, reason=data.reason)
    db.commit()

    from app.telemetry import publish_realtime_event
    publish_realtime_event("channel:events", {
        "type": "mission.reassigned",
        "incident_id": inc.id,
        "old_mission_id": old_m.id,
        "new_mission_id": new_m.id,
        "ambulance_id": new_amb.id,
        "responder_id": new_resp.id,
    })
    return {"message": "Mission reassigned successfully", "new_mission": serial(new_m)}


class TriagePatientItem(BaseModel):
    id: str | None = None
    name: str = "Unidentified Patient"
    start_triage_color: str = "red"
    triage_priority: str = "immediate"
    age: int | None = None
    gender: str | None = None
    condition_summary: str | None = None
    requested_department: str | None = None
    required_bed_category: str | None = None
    assigned_hospital_id: str | None = None


class IncidentTriageInput(BaseModel):
    patients: list[TriagePatientItem]


@router.post("/incidents/{id}/triage")
def record_start_triage(
    id: str,
    data: IncidentTriageInput,
    user=Depends(roles("operator", "admin", "responder")),
    db=Depends(get_db),
):
    i = get_incident(db, id, user, True)
    color_map = {
        "immediate": "red",
        "delayed": "yellow",
        "minor": "green",
        "deceased": "black",
        "red": "red",
        "yellow": "yellow",
        "green": "green",
        "black": "black",
    }
    priority_map = {
        "red": "immediate",
        "yellow": "delayed",
        "green": "minor",
        "black": "deceased",
        "immediate": "immediate",
        "delayed": "delayed",
        "minor": "minor",
        "deceased": "deceased",
    }

    triage_counts = {"immediate": 0, "delayed": 0, "minor": 0, "deceased": 0}
    saved_patients = []

    for item in data.patients:
        norm_color = color_map.get(item.start_triage_color.lower(), color_map.get(item.triage_priority.lower(), "red"))
        norm_priority = priority_map.get(norm_color, "immediate")
        triage_counts[norm_priority] += 1

        if item.id:
            p = db.get(Patient, item.id)
            if p and p.incident_id == i.id:
                p.name = item.name
                p.start_triage_color = norm_color
                p.triage_priority = norm_priority
                p.age = item.age
                p.gender = item.gender
                p.condition_summary = item.condition_summary
                p.requested_department = item.requested_department
                p.required_bed_category = item.required_bed_category
                if item.assigned_hospital_id:
                    p.assigned_hospital_id = item.assigned_hospital_id
                saved_patients.append(p)
                continue

        p = Patient(
            incident_id=i.id,
            name=item.name,
            start_triage_color=norm_color,
            triage_priority=norm_priority,
            age=item.age,
            gender=item.gender,
            condition_summary=item.condition_summary,
            requested_department=item.requested_department,
            required_bed_category=item.required_bed_category,
            assigned_hospital_id=item.assigned_hospital_id,
        )
        db.add(p)
        saved_patients.append(p)

    i.triage_summary = triage_counts
    i.casualties_count = len(saved_patients)
    if triage_counts["immediate"] > 0:
        i.priority = "critical"
    elif triage_counts["delayed"] > 0 and i.priority in ("unassessed", "low", "medium"):
        i.priority = "high"

    audit(db, "incident.triage_updated", i.id, user, triage_summary=triage_counts, total_patients=len(saved_patients))
    db.commit()

    return {
        "incident_id": i.id,
        "casualties_count": i.casualties_count,
        "triage_summary": i.triage_summary,
        "patients": [serial(p) for p in saved_patients],
    }


@router.get("/incidents/{id}/triage")
def get_incident_triage(
    id: str,
    user=Depends(roles("operator", "admin", "responder", "hospital", "analyst")),
    db=Depends(get_db),
):
    i = get_incident(db, id, user)
    patients = db.scalars(scoped_patients(i.id, user)).all()
    rows = [serial(patient) for patient in patients]
    if user.role not in OPS:
        for row in rows:
            row.pop("non_transport_reason", None)
            row.pop("non_transport_recorded_by_id", None)
    return {
        "incident_id": i.id,
        "casualties_count": i.casualties_count or len(patients),
        "triage_summary": (i.triage_summary or {}) if user.role not in ("hospital", "responder") else {},
        "patients": rows,
    }


@router.get("/incidents/{id}/duplicates")
def find_potential_duplicates(
    id: str,
    radius_meters: float = Query(1000.0, ge=50, le=10000),
    window_hours: float = Query(4.0, ge=0.5, le=48),
    user=Depends(roles("operator", "admin")),
    db=Depends(get_db),
):
    i = get_incident(db, id, user)
    if i.latitude is None or i.longitude is None:
        return {"duplicates": [], "message": "Incident has no coordinates"}

    since = now() - timedelta(hours=window_hours)
    candidates = select(Incident).where(
        Incident.id != i.id,
        Incident.created_at >= since,
        Incident.latitude.isnot(None),
        Incident.longitude.isnot(None),
        ~Incident.status.in_(["duplicate", "rejected", "closed"]),
    )
    if user.role == "operator":
        candidates = candidates.where(or_(
            Incident.organization_id.is_(None), Incident.organization_id == user.organization_id,
        ))

    matches = []
    for cand in db.scalars(candidates):
        dist_m = haversine(i.latitude, i.longitude, cand.latitude, cand.longitude) * 1000.0
        if dist_m <= radius_meters:
            matches.append({
                "id": cand.id,
                "case_id": cand.case_id,
                "category": cand.category,
                "description": cand.description,
                "address": cand.address,
                "distance_meters": round(dist_m, 1),
                "created_at": cand.created_at.isoformat(),
                "status": cand.status,
                "priority": cand.priority,
            })
    matches.sort(key=lambda x: x["distance_meters"])
    return {"incident_id": i.id, "search_radius_meters": radius_meters, "duplicates": matches}


class MergeIncidentRequest(BaseModel):
    duplicate_incident_id: str
    reason: str | None = None


@router.post("/incidents/{id}/merge")
def merge_duplicate_incident(
    id: str,
    data: MergeIncidentRequest,
    user=Depends(roles("operator", "admin")),
    db=Depends(get_db),
):
    primary = get_incident(db, id, user, True)
    duplicate = get_incident(db, data.duplicate_incident_id, user, True)
    if duplicate.id == primary.id:
        raise HTTPException(422, "Cannot merge incident into itself")
    if duplicate.status == "duplicate":
        raise HTTPException(409, "Incident is already merged")

    require_external_response_settled(db, duplicate.id)
    prev_status = duplicate.status
    duplicate.status = "duplicate"
    duplicate.duplicate_of = primary.id
    duplicate.merged_at = now()

    reports = db.scalars(select(Report).where(Report.incident_id == duplicate.id)).all()
    for r in reports:
        db.add(Report(
            incident_id=primary.id,
            text=f"[Merged from {duplicate.case_id or duplicate.id[:8]}]: {r.text}",
        ))

    db.add(IncidentStatusHistory(
        incident_id=duplicate.id,
        previous_status=prev_status,
        new_status="duplicate",
        actor_id=user.id,
        notes=f"Merged into {primary.case_id or primary.id}. Reason: {data.reason or 'Duplicate report'}",
    ))
    audit(db, "incident.merged", primary.id, user, duplicate_id=duplicate.id, reason=data.reason)
    db.commit()

    return {"message": "Incident merged successfully", "primary_id": primary.id, "duplicate_id": duplicate.id}


class UnmergeIncidentRequest(BaseModel):
    duplicate_incident_id: str
    reason: str | None = None


@router.post("/incidents/{id}/unmerge")
def unmerge_incident(
    id: str,
    data: UnmergeIncidentRequest,
    user=Depends(roles("operator", "admin")),
    db=Depends(get_db),
):
    primary = get_incident(db, id, user, True)
    duplicate = db.get(Incident, data.duplicate_incident_id)
    if not duplicate or duplicate.duplicate_of != primary.id:
        raise HTTPException(404, "Merged duplicate record not found")

    duplicate.status = "reported"
    duplicate.duplicate_of = None
    duplicate.merged_at = None

    db.add(IncidentStatusHistory(
        incident_id=duplicate.id,
        previous_status="duplicate",
        new_status="reported",
        actor_id=user.id,
        notes=f"Unmerged from {primary.case_id or primary.id}. Reason: {data.reason or 'Separated incident'}",
    ))
    audit(db, "incident.unmerged", primary.id, user, duplicate_id=duplicate.id, reason=data.reason)
    db.commit()

    return {"message": "Incident unmerged successfully", "primary_id": primary.id, "unmerged_id": duplicate.id}


class HoaxFlagRequest(BaseModel):
    reason: str
    is_hoax: bool = True


@router.post("/incidents/{id}/flag-hoax")
def flag_incident_hoax(
    id: str,
    data: HoaxFlagRequest,
    user=Depends(roles("operator", "admin")),
    db=Depends(get_db),
):
    i = get_incident(db, id, user, True)
    i.is_hoax = data.is_hoax
    i.hoax_reason = data.reason if data.is_hoax else None
    i.hoax_flagged_by_id = user.id if data.is_hoax else None

    if data.is_hoax:
        require_external_response_settled(db, i.id)
        active_m = db.scalar(
            select(Mission).where(
                Mission.incident_id == i.id,
                ~Mission.status.in_(["completed", "cancelled"]),
            )
        )
        if active_m:
            active_m.status = "cancelled"
            active_m.cancel_reason = f"Incident flagged as hoax: {data.reason}"
            active_m.cancelled_at = now()

        prev_status = i.status
        i.status = "rejected"
        db.add(IncidentStatusHistory(
            incident_id=i.id,
            previous_status=prev_status,
            new_status="rejected",
            actor_id=user.id,
            notes=f"Flagged as hoax: {data.reason}",
        ))

    audit(db, "incident.hoax_flagged", i.id, user, is_hoax=data.is_hoax, reason=data.reason)
    db.commit()
    return {"message": "Incident hoax status updated", "is_hoax": i.is_hoax, "incident_status": i.status}

