from datetime import timedelta

import pytest
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import Capacity, Department, Hospital, now
from conftest import report, verify


def test_recommendations_distinguish_stale_and_confirmed_bed_categories(client, staff, authenticated):
    operator, coordinator = authenticated("operator"), authenticated("hospital")
    with SessionLocal.begin() as db:
        first = db.get(Capacity, staff["capacity"])
        first.total = 6
        first.out_of_service = 2
        icu = Capacity(department_id=first.department_id, kind="icu", total=5, occupied=1,
                       out_of_service=1, confirmed_at=now() - timedelta(days=1))
        db.add(icu)
        db.flush()
        icu_id = icu.id

    incident, _ = report(client)
    verify(operator, incident)
    url = f"/api/v1/incidents/{incident}/hospital-recommendations"

    def result():
        response = operator.get(url)
        assert response.status_code == 200, response.text
        return next(item for item in response.json() if item["hospital_id"] == staff["hospital_id"])

    initial = result()
    categories = {row["capacity_id"]: row for row in initial["bed_options"]}
    assert categories[staff["capacity"]]["freshness"] == "unconfirmed"
    assert categories[icu_id]["freshness"] == "stale"
    assert initial["fresh_available_beds"] == 0
    assert initial["total_available_beds"] == 7
    assert initial["estimated_eta_minutes"] is None

    confirmation = coordinator.patch(f"/api/v1/capacities/{staff['capacity']}", json={
        "total": 6, "occupied": 1, "out_of_service": 2, "reason": "Synthetic bed count confirmed",
    })
    assert confirmation.status_code == 200, confirmation.text
    updated = result()
    assert updated["fresh_available_beds"] == 3
    assert updated["capacity_needs_confirmation"]
    categories = {row["capacity_id"]: row for row in updated["bed_options"]}
    assert categories[staff["capacity"]]["freshness"] == "fresh"
    assert categories[icu_id]["freshness"] == "stale"
    assert categories[staff["capacity"]]["confirmed_at"]


def test_bed_total_constraint_rejects_overallocation(client, staff, authenticated):
    with pytest.raises(IntegrityError):
        with SessionLocal.begin() as db:
            capacity = db.get(Capacity, staff["capacity"])
            assert db.get(Department, capacity.department_id).hospital_id == staff["hospital_id"]
            capacity.occupied = capacity.total
            capacity.out_of_service = 1

def test_hospital_rank_preserves_distance_when_display_scores_reach_maximum(client, staff, authenticated):
    with SessionLocal.begin() as db:
        nearest = db.get(Hospital, staff["hospital_id"])
        nearest.name = "Zulu hospital"
        nearest.latitude, nearest.longitude = 13.631, 79.411
        capacity = db.get(Capacity, staff["capacity"])
        capacity.total = 10
        capacity.confirmed_at = now()
        farther = Hospital(name="Alpha hospital", organization_id=nearest.organization_id,
                           latitude=13.66, longitude=79.44)
        db.add(farther)
        db.flush()
        department = Department(name="Emergency", hospital_id=farther.id)
        db.add(department)
        db.flush()
        db.add(Capacity(department_id=department.id, kind="emergency", total=10, confirmed_at=now()))
    incident_id, _ = report(client, latitude=13.63, longitude=79.41)
    operator = authenticated("operator")
    verify(operator, incident_id)
    response = operator.get(f"/api/v1/incidents/{incident_id}/hospital-recommendations")
    assert response.status_code == 200
    recommendations = response.json()
    assert [item["name"] for item in recommendations[:2]] == ["Zulu hospital", "Alpha hospital"]
    assert all(item["score"] == 99 for item in recommendations[:2])
