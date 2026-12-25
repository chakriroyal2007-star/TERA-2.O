from datetime import timedelta

from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import VoiceRecording, now


def test_voice_draft_requires_creator_cookie_and_is_immutable_after_submission(client):
    audio = b"\x1a\x45\xdf\xa3TEST_PAYLOAD:Two people are safe after the collision.\n" + b"\x00" * 150
    uploaded = client.post("/api/v1/speech/recordings", files={"file": ("synthetic.webm", audio, "audio/webm")})
    assert uploaded.status_code == 201, uploaded.text
    assert "HttpOnly" in uploaded.headers["set-cookie"]
    assert "SameSite=strict" in uploaded.headers["set-cookie"]
    recording_id = uploaded.json()["id"]
    recording = f"/api/v1/speech/recordings/{recording_id}"
    transcript = f"/api/v1/speech/transcripts/{recording_id}"
    corrected = {"corrected_transcript": "Two people are safe after the collision near the station."}
    result = client.post(recording + "/transcribe")
    assert result.status_code == 200, result.text
    job = f"/api/v1/speech/jobs/{result.json()['job_id']}"
    assert client.get(transcript).headers["cache-control"] == "no-store"
    assert client.get(job).status_code == 200

    submission = {"recording_id": recording_id, "category": "road_collision",
                  "description": "Synthetic voice report fixture", "address": "Synthetic pickup location"}
    with TestClient(app) as unrelated_browser:
        for path in (recording, recording + "/audio", transcript, job):
            assert unrelated_browser.get(path).status_code == 404
        assert unrelated_browser.post(transcript + "/correct", json=corrected).status_code == 404
        assert unrelated_browser.post("/api/v1/voice/extract", json={"recording_id": recording_id}).status_code == 404
        assert unrelated_browser.post("/api/v1/incidents", json=submission).status_code == 404

    assert client.post(transcript + "/correct", json=corrected).status_code == 200
    replay = client.post(recording + "/transcribe").json()
    assert replay["corrected_transcript"] == corrected["corrected_transcript"]
    submitted = client.post("/api/v1/incidents", json=submission)
    assert submitted.status_code == 201, submitted.text
    assert client.post(transcript + "/correct", json=corrected).status_code == 409
    assert client.get(transcript).status_code == 404
    assert client.get(recording).json()["incident_id"] == submitted.json()["id"]


def test_expired_voice_cookie_cannot_recover_draft(client):
    audio = b"\x1a\x45\xdf\xa3TEST_PAYLOAD:Fixture recording without dispatch.\n" + b"\x00" * 150
    uploaded = client.post("/api/v1/speech/recordings", files={"file": ("synthetic.webm", audio, "audio/webm")})
    assert uploaded.status_code == 201, uploaded.text
    recording_id = uploaded.json()["id"]
    with SessionLocal.begin() as db:
        db.get(VoiceRecording, recording_id).draft_access_expires_at = now() - timedelta(seconds=1)
    assert client.get(f"/api/v1/speech/recordings/{recording_id}").status_code == 404


def test_review_history_survives_followups_reextraction_and_submission(client):
    original = "Twenty people were in a collision. Ten people are safe."
    audio = b"\x1a\x45\xdf\xa3TEST_PAYLOAD:" + original.encode() + b"\n" + b"\x00" * 150
    intake = client.post("/api/v1/voice/transcribe", files={"file": ("fixture.webm", audio, "audio/webm")})
    assert intake.status_code == 200, intake.text
    recording_id = intake.json()["recording_id"]
    transcript = f"/api/v1/speech/transcripts/{recording_id}"
    first = "Twenty people were in a collision. Twelve people are safe."
    revision = client.post(transcript + "/correct", json={"expected_revision": 0, "corrected_transcript": first})
    assert revision.status_code == 200, revision.text
    assert revision.json()["transcript_revision"] == 1
    assert revision.json()["extraction"]["assistance_needed"] == 8
    replay = client.post(transcript + "/correct", json={"expected_revision": 0, "corrected_transcript": first})
    assert replay.status_code == 200 and len(replay.json()["correction_history"]) == 1

    later = "Correction: fourteen people are safe."
    followup = client.post(f"/api/v1/voice/recordings/{recording_id}/follow-up", json={"message": later})
    assert followup.status_code == 200 and followup.json()["extraction"]["assistance_needed"] == 6
    updated_text = "Twenty people were in a collision near the gate. Twelve are safe."
    stale = client.post(transcript + "/correct", json={"expected_revision": 0, "corrected_transcript": updated_text})
    assert stale.status_code == 409
    current = client.post(transcript + "/correct", json={"expected_revision": 1, "corrected_transcript": updated_text})
    assert current.status_code == 200, current.text
    assert current.json()["transcript_revision"] == 2
    assert current.json()["extraction"]["assistance_needed"] == 6
    extracted = client.post("/api/v1/voice/extract", json={"recording_id": recording_id}).json()
    assert extracted["assistance_needed"] == 6

    saved = client.get(transcript).json()
    assert saved["original_transcript"] == original
    assert saved["corrected_transcript"] == updated_text
    assert [entry["previous_text"] for entry in saved["correction_history"]] == [first, original]
    assert saved["extraction"]["conversation"][0]["content"] == later

    data = {"recording_id": recording_id, "category": "road_collision", "description": updated_text,
            "address": "Synthetic gate", "casualties_count": 6}
    assert client.post("/api/v1/incidents", json={**data, "expected_transcript_revision": 1}).status_code == 409
    assert client.post("/api/v1/incidents", json={**data, "expected_transcript_revision": 2}).status_code == 201
