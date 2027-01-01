"""Availability of new reports on the public emergency intake."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .config import is_production_intake_environment, settings, uses_public_intake_gate
from .db import get_db
from .models import now
from .worker_status import worker_statuses
from .workflow import staffed_coverage_areas

router = APIRouter(tags=["Public emergency reporting"])


def public_intake_state(db: Session):
    from .main import readiness_status

    config = settings()
    if config.hosted_workflow_demo:
        return "workflow_demo" if readiness_status(db)["status"] == "ready" else "unavailable"
    if not uses_public_intake_gate():
        return "open"
    if (not is_production_intake_environment() or not config.public_emergency_intake_enabled
            or config.testing or config.demo_mode or config.dev_mode):
        return "preview"
    if config.pilot_dispatch_enforced and worker_statuses(False)["reservation"]["status"] != "running":
        return "unavailable"
    if readiness_status(db)["status"] != "ready":
        return "unavailable"
    if not config.pilot_dispatch_enforced:
        return "report_only"
    try:
        staffed = staffed_coverage_areas(db, now())
        return "open" if any(area.supported_categories for area, _ in staffed) else "unstaffed"
    except SQLAlchemyError:
        return "unavailable"


def require_public_intake(db: Annotated[Session, Depends(get_db)]):
    state = public_intake_state(db)
    if state not in ("open", "report_only", "workflow_demo"):
        raise HTTPException(503, "TERA is not accepting new emergency reports. Call 112 for immediate help in India.")
    return state


@router.get("/public/intake-status")
def public_intake_status(db: Annotated[Session, Depends(get_db)]):
    return {"state": public_intake_state(db)}
