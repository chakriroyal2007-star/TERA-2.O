"""Availability of new reports on the public emergency intake."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from .config import is_production_intake_environment, media_storage_is_ephemeral, settings, uses_public_intake_gate
from .db import get_db
from .models import now
from .worker_status import worker_statuses
from .workflow import staffed_coverage_areas

router = APIRouter(tags=["Public emergency reporting"])


def public_intake_state(db):
    config = settings()
    if not uses_public_intake_gate():
        return "open"
    if (not is_production_intake_environment() or not config.public_emergency_intake_enabled or not config.pilot_dispatch_enforced
            or config.testing or config.demo_mode or config.dev_mode):
        return "preview"
    if media_storage_is_ephemeral() or worker_statuses(False)["reservation"]["status"] != "running":
        return "unavailable"
    try:
        staffed = staffed_coverage_areas(db, now())
        return "open" if any(area.supported_categories for area, _ in staffed) else "unstaffed"
    except SQLAlchemyError:
        return "unavailable"


def require_public_intake(db=Depends(get_db)):
    if public_intake_state(db) != "open":
        raise HTTPException(503, "TERA is not accepting new emergency reports. Call 112 for immediate help in India.")


@router.get("/public/intake-status")
def public_intake_status(db=Depends(get_db)):
    return {"state": public_intake_state(db)}
