from types import SimpleNamespace
from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from app import evidence, telemetry


def test_production_storage_failure_does_not_write_locally(monkeypatch, tmp_path):
    monkeypatch.setattr(evidence, 'settings', lambda: SimpleNamespace(environment='production', recordings_dir=str(tmp_path), s3_bucket='private'))
    monkeypatch.setattr(evidence, 'storage', lambda: (_ for _ in ()).throw(OSError('unavailable')))
    with pytest.raises(HTTPException) as exc:
        evidence.save_evidence_data('case/file', b'private', 'text/plain')
    assert exc.value.status_code == 503
    assert not list(tmp_path.rglob('*'))


def test_revoked_consent_prevents_gps_update(monkeypatch):
    monkeypatch.setattr(telemetry, 'settings', lambda: SimpleNamespace(testing=False))
    mission = SimpleNamespace(location_at=None, telemetry_consent=True)
    data = telemetry.TelemetryInput(latitude=1, longitude=2, consent=False, recorded_at=datetime.now(timezone.utc))
    with pytest.raises(HTTPException) as exc:
        telemetry.ingest_mission_telemetry(None, mission, data)
    assert exc.value.status_code == 403
