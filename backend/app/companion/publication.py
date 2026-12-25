from sqlalchemy import or_, select

from app.config import settings
from app.models import EmergencyProtocol, EmergencyProtocolVersion, now


def published_versions():
    return select(EmergencyProtocolVersion).where(
        EmergencyProtocolVersion.medical_approval_status == "approved",
        or_(EmergencyProtocolVersion.review_due_date.is_(None),
            EmergencyProtocolVersion.review_due_date > now()),
    )


def requires_clinical_publication() -> bool:
    return settings().environment.strip().lower() != "development"



def current_session_version(db, session):
    if not session.current_version_id:
        return None
    return db.scalar(published_versions().join(EmergencyProtocol).where(
        EmergencyProtocolVersion.id == session.current_version_id,
        EmergencyProtocol.id == session.current_protocol_id,
        EmergencyProtocol.status == "approved",
    ))
