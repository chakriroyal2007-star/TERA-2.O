"""Release expired, unarrived hospital reservations in bounded transactions."""

import logging
import time

from sqlalchemy import select

from .db import SessionLocal
from .models import Referral, Reservation, now
from .workflow import lock_referral, release_referral_reservation

from .worker_status import WorkerHeartbeat

logger = logging.getLogger(__name__)


def expire_due_reservations(limit=50):
    with SessionLocal() as db:
        candidates = db.scalars(select(Reservation.referral_id).join(Referral).where(
            Reservation.status == "reserved", Reservation.expires_at <= now(), Referral.status == "accepted",
        ).order_by(Reservation.expires_at, Reservation.id).limit(limit)).all()

    released = 0
    for referral_id in candidates:
        with SessionLocal.begin() as db:
            referral, incident, hospital = lock_referral(db, referral_id, skip_locked=True)
            if referral and release_referral_reservation(db, referral, incident, hospital, "expired"):
                released += 1
    return released


def main():
    logging.basicConfig(level=logging.INFO)
    heartbeat = WorkerHeartbeat("reservation")
    while True:
        try:
            released = expire_due_reservations()
            heartbeat.publish("running")
            if released:
                logger.info("Released %d expired hospital reservations", released)
            if released < 50:
                time.sleep(15)
        except Exception as exc:
            heartbeat.publish("error")
            logger.error("Hospital reservation cleanup failed: %s", type(exc).__name__)
            time.sleep(15)


if __name__ == "__main__":
    main()
