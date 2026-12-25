from datetime import timedelta

from .config import settings
from .models import now


def capacity_snapshot(capacity, observed_at=None):
    observed_at = observed_at or now()
    beds = capacity.total - capacity.occupied - capacity.reserved - (capacity.out_of_service or 0)
    confirmed_at = capacity.confirmed_at
    if beds < 0:
        freshness = "invalid"
    elif confirmed_at is None or confirmed_at > observed_at:
        freshness = "unconfirmed"
    elif observed_at - confirmed_at >= timedelta(minutes=settings().hospital_capacity_fresh_minutes):
        freshness = "stale"
    else:
        freshness = "fresh"
    return {
        "available": max(0, beds),
        "freshness": freshness,
        "confirmed_at": confirmed_at,
    }
