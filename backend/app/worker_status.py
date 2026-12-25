"""Short-lived worker status for the administrator's deployment view."""

import json
import logging
from time import monotonic

from .models import now
from .security import redis

logger = logging.getLogger(__name__)
WORKERS = ("reservation", "responder_email")
HEARTBEAT_INTERVAL_SECONDS = 15
HEARTBEAT_TTL_SECONDS = 90


class WorkerHeartbeat:
    def __init__(self, worker: str):
        self.key = f"tera:worker:{worker}"
        self.last_attempt = float("-inf")
        self.last_status = None

    def publish(self, status: str) -> None:
        current = monotonic()
        if self.last_status == status and current - self.last_attempt < HEARTBEAT_INTERVAL_SECONDS:
            return

        self.last_attempt = current
        self.last_status = status
        try:
            state = {"status": status, "observed_at": now().isoformat()}
            redis.set(self.key, json.dumps(state), ex=HEARTBEAT_TTL_SECONDS)
        except Exception as exc:
            logger.warning("Worker heartbeat unavailable: %s", type(exc).__name__)


def worker_statuses(notifications_enabled: bool) -> dict:
    result = {}
    for worker in WORKERS:
        if worker == "responder_email" and not notifications_enabled:
            result[worker] = {"status": "disabled", "observed_at": None}
            continue
        try:
            value = redis.get(f"tera:worker:{worker}")
            state = json.loads(value) if value else {}
        except Exception:
            result[worker] = {"status": "monitor_unavailable", "observed_at": None}
        else:
            result[worker] = {
                "status": state.get("status", "not_reporting"),
                "observed_at": state.get("observed_at"),
            }
    return result
