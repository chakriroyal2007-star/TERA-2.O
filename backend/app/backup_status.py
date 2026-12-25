"""Read the backup runner's limited status files without archive access."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from .config import settings
from .models import now


def read_marker(directory: Path, name: str):
    try:
        with (directory / name).open() as marker:
            result, timestamp = marker.read(64).split()
        if result in ("succeeded", "failed"):
            return result, datetime.fromtimestamp(int(timestamp), tz=timezone.utc)
    except (OSError, ValueError, OverflowError):
        pass
    return None, None


def backup_status():
    config = settings()
    success_at = None
    if not config.backup_status_dir:
        status = "not_configured"
    else:
        directory = Path(config.backup_status_dir)
        outcome, success_at = read_marker(directory, "latest-success")
        if outcome != "succeeded":
            success_at = None
        attempt, attempt_at = read_marker(directory, "latest-attempt")
        current = now()
        if (success_at and success_at > current) or (attempt_at and attempt_at > current):
            status = "status_unavailable"
        elif attempt == "failed" and (success_at is None or attempt_at >= success_at):
            status = "last_attempt_failed"
        elif not success_at:
            status = "no_verified_backup"
        elif current - success_at > timedelta(hours=config.backup_max_age_hours):
            status = "overdue"
        else:
            status = "current"
    return {"status": status, "last_success_at": success_at}
