import pytest
from sqlalchemy import update
from app.models import (
    EmergencyProtocol,
    EmergencyProtocolTranslation,
    EmergencyProtocolVersion,
    Incident,
)
from app.db import SessionLocal
from app.companion.knowledge import seed_emergency_knowledge


@pytest.fixture
def db_session(isolated_database):
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def seed_reviewed_test_protocols(db_session):
    seed_emergency_knowledge(db_session)
    db_session.execute(update(EmergencyProtocol).values(status="approved"))
    db_session.execute(update(EmergencyProtocolVersion).values(medical_approval_status="approved"))
    db_session.execute(update(EmergencyProtocolTranslation).values(medical_review_verified=True))
    db_session.commit()


def test_seed_knowledge_base(client, db_session):
    result = seed_emergency_knowledge(db_session)
    assert result["status"] == "success"
    assert result["protocols_seeded"] >= 13
    assert result["steps_seeded"] >= 23
    assert result["translations_seeded"] >= 138

    assert client.get("/api/v1/companion/protocols").json() == []

    # Verify protocols in database
    protocols = db_session.query(EmergencyProtocol).all()
    categories = {p.category for p in protocols}
    assert "severe_bleeding" in categories
    assert "cardiac" in categories
    assert "unconsciousness" in categories
    assert "road_accidents" in categories
    assert "burns" in categories


def test_companion_session_creation(client, db_session, authenticated):
    seed_reviewed_test_protocols(db_session)

    # 1. Create a public incident
    incident = Incident(
        category="medical",
        description="Severe blood loss from leg wound after collision",
        address="Tirupati Bypass Road",
        tracking_hash="hash_test_123",
    )
    db_session.add(incident)
    db_session.commit()

    # 2. Start companion session in Telugu
    resp = client.post(
        "/api/v1/companion/sessions",
        json={
            "incident_id": str(incident.id),
            "channel": "web_voice",
            "language": "te",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "session_id" in data
    assert data["web_voice_session"] is None
    assert data["language"] == "te"
    assert len(data["messages"]) >= 2

    # Verify first messages contain Telugu AI disclosure and first step instruction
    first_msg = data["messages"][0]["content"]
    second_msg = data["messages"][1]["content"]
    assert "టెరా" in first_msg or "TERA" in first_msg or "వైద్య" in first_msg
    assert len(second_msg) > 10

    session_id = data["session_id"]

    # 3. Post a message from citizen in Telugu
    msg_resp = client.post(
        f"/api/v1/companion/sessions/{session_id}/messages",
        json={
            "message": "నేను గుడ్డతో గట్టిగా నొక్కాను",
            "language": "te",
        },
    )
    assert msg_resp.status_code == 200
    msg_data = msg_resp.json()
    assert "ai_reply" in msg_data

    # 4. Confirm action step completion
    action_resp = client.post(
        f"/api/v1/companion/sessions/{session_id}/actions",
        json={
            "step_number": 1,
            "status": "completed_by_citizen",
            "notes": "Citizen verified direct pressure applied",
        },
    )
    assert action_resp.status_code == 200
    action_data = action_resp.json()
    assert action_data["status"] == "recorded"
    assert action_data["action_status"] == "completed_by_citizen"

    # 5. Report condition deterioration
    cond_resp = client.post(
        f"/api/v1/companion/sessions/{session_id}/conditions",
        json={
            "condition_type": "consciousness",
            "description": "Patient is losing consciousness and becoming unresponsive",
            "severity_change": "worsened",
        },
    )
    assert cond_resp.status_code == 200
    cond_data = cond_resp.json()
    assert cond_data["status"] == "recorded"
    assert cond_data["escalated"] is True

    # 6. Complete handover by operator
    op_client = authenticated("operator")
    handover_resp = op_client.post(
        f"/api/v1/companion/sessions/{session_id}/handover",
        json={
            "responder_type": "ambulance",
            "responder_id": "AMB-108",
            "notes": "Paramedic crew on scene",
        },
    )
    assert handover_resp.status_code == 200
    handover_data = handover_resp.json()
    assert handover_data["status"] == "handover_completed"
    assert "summary" in handover_data


def test_companion_outbound_call_consent(client, db_session, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings(), "sarvam_api_key", "isolated-speech-api-key")
    monkeypatch.setattr(settings(), "sarvam_live_callbacks_enabled", False)
    seed_reviewed_test_protocols(db_session)

    incident = Incident(
        category="medical",
        description="Patient feeling severe chest pressure",
        address="Near Railway Station",
        tracking_hash="hash_trk_456",
    )
    db_session.add(incident)
    db_session.commit()

    # 1. Reject if callback_consented is False
    fail_resp = client.post(
        "/api/v1/companion/callbacks",
        json={
            "incident_id": str(incident.id),
            "phone_number": "+919876543210",
            "language": "hi",
            "callback_consented": False,
        },
    )
    assert fail_resp.status_code == 400
    assert "Explicit citizen consent is mandatory" in fail_resp.json()["detail"]

    # A speech key alone must never enable telephony.
    response = client.post(
        "/api/v1/companion/callbacks",
        json={
            "incident_id": str(incident.id),
            "phone_number": "+919876543210",
            "language": "hi",
            "callback_consented": True,
            "ai_disclosure_acknowledged": True,
            "recording_consented": True,
        },
    )
    assert response.status_code == 503
    assert "disabled" in response.json()["detail"]
    from app.models import AICallbackAttempt
    assert db_session.query(AICallbackAttempt).count() == 0


def test_operator_takeover_control(client, db_session, authenticated):
    seed_reviewed_test_protocols(db_session)

    incident = Incident(
        category="cardiac",
        description="Patient collapsed, suspected cardiac arrest",
        address="Alipiri Road",
        tracking_hash="hash_cardiac_789",
    )
    db_session.add(incident)
    db_session.commit()

    # Create session
    sess_resp = client.post(
        "/api/v1/companion/sessions",
        json={
            "incident_id": str(incident.id),
            "language": "en",
            "channel": "web_voice",
        },
    )
    session_id = sess_resp.json()["session_id"]

    # Unauthenticated citizen cannot take over
    unauth_resp = client.post(f"/api/v1/companion/sessions/{session_id}/takeover")
    assert unauth_resp.status_code in (401, 403)

    # Operator takes over
    op_client = authenticated("operator")
    takeover_resp = op_client.post(f"/api/v1/companion/sessions/{session_id}/takeover")
    assert takeover_resp.status_code == 200
    takeover_data = takeover_resp.json()
    assert takeover_data["status"] == "taken_over"
    assert takeover_data["session_status"] == "human_takeover"


def test_companion_multilingual_step_retrieval(client, db_session):
    seed_reviewed_test_protocols(db_session)

    incident = Incident(
        category="burns",
        description="Severe hot oil scald burn on arms",
        address="Market Yard",
        tracking_hash="hash_burns_999",
    )
    db_session.add(incident)
    db_session.commit()

    for lang in ["en", "te", "hi", "ta", "kn", "ml"]:
        resp = client.post(
            "/api/v1/companion/sessions",
            json={
                "incident_id": str(incident.id),
                "language": lang,
                "channel": "web_voice",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["language"] == lang
        assert len(data["messages"]) >= 2


def test_sarvam_webhook_processing(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings(), "sarvam_webhook_secret", "isolated-provider-webhook-secret")
    # Simulate inbound Sarvam telephony webhook
    webhook_payload = {
        "call_id": "sarvam-call-101",
        "attempt_id": "att-101",
        "event_type": "call_answered",
        "timestamp": "2026-11-07T20:30:00Z",
    }
    assert client.post("/api/v1/companion/webhooks/sarvam", json=webhook_payload).status_code == 401
    resp = client.post("/api/v1/companion/webhooks/sarvam", json=webhook_payload, headers={"Authorization": "Bearer isolated-provider-webhook-secret"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_sarvam_https_tool_get_protocol(client, db_session):
    seed_reviewed_test_protocols(db_session)

    # Mid-call HTTPS tool invocation from Sarvam AI agent
    tool_resp = client.post(
        "/api/v1/companion/tools/get_approved_protocol",
        json={
            "category": "bleeding",
            "language": "te",
        },
    )
    assert tool_resp.status_code == 200
    data = tool_resp.json()
    assert data["found"] is True
    assert "protocol_id" in data
    assert "protocol_title" in data or "step1_instruction" in data


def test_public_protocol_catalog_uses_only_current_approved_versions(client, db_session):
    from datetime import datetime, timedelta, timezone
    from app.models import EmergencyProtocolStep

    protocol = EmergencyProtocol(id="reviewed-example", category="test", subtype="test",
                                 title="Synthetic protocol", summary="Clinical publishing fixture", status="approved")
    db_session.add(protocol)
    db_session.flush()
    approved = EmergencyProtocolVersion(protocol_id=protocol.id, version_number=1, medical_approval_status="approved")
    draft = EmergencyProtocolVersion(protocol_id=protocol.id, version_number=2, medical_approval_status="draft")
    db_session.add_all([approved, draft])
    db_session.flush()
    step = EmergencyProtocolStep(version_id=approved.id, step_number=1, instruction_title="Test step",
                                 instruction_text="Reviewed fixture", expected_action="Test action")
    db_session.add(step)
    db_session.flush()
    db_session.add(EmergencyProtocolTranslation(
        version_id=approved.id, step_id=step.id, language="hi", translated_title="Draft",
        translated_instruction="Unreviewed fixture", medical_review_verified=False,
    ))
    db_session.commit()

    path = "/api/v1/companion/protocols"
    detail = client.get(f"{path}/{protocol.id}").json()
    assert detail["version"] == 1
    assert detail["steps"][0]["translations"] == {}
    assert any(item["id"] == protocol.id for item in client.get(path).json())
    tool_path = "/api/v1/companion/tools/get_approved_protocol"
    query = {"category": "test", "language": "hi"}
    result = client.post(tool_path, json=query).json()
    assert result["found"] is True
    assert result["step_1_instruction"] == "Reviewed fixture"

    approved.review_due_date = datetime.now(timezone.utc) - timedelta(days=1)
    db_session.commit()
    assert client.get(f"{path}/{protocol.id}").status_code == 404
    assert client.get(path).json() == []
    assert client.post(tool_path, json=query).json()["found"] is False


def test_session_history_withholds_withdrawn_guidance(client, db_session):
    from datetime import timedelta

    from app.models import EmergencyAssistanceSession, EmergencyConversationMessage, now

    seed_reviewed_test_protocols(db_session)
    incident = Incident(
        category="burns", description="Fixture hot oil burn", address="Test location",
        tracking_hash="fixture-guidance-withdrawal",
    )
    db_session.add(incident)
    db_session.commit()
    root = "/api/v1/companion/sessions"
    created = client.post(root, json={"incident_id": str(incident.id), "language": "en"}).json()
    session_id = created["session_id"]
    path = f"{root}/{session_id}"
    instruction = created["active_action"]["instruction"]

    uncertain = client.post(f"{path}/messages", json={"message": "I have not completed it"}).json()
    assert uncertain["current_step_number"] == 1
    assert uncertain["action_confirmed"] is False
    visible = client.get(path).json()
    assert visible["clinical_guidance_available"] is True
    assert visible["actions"][0]["instruction"] == instruction

    session = db_session.get(EmergencyAssistanceSession, session_id)
    version = db_session.get(EmergencyProtocolVersion, session.current_version_id)
    version.review_due_date = now() - timedelta(seconds=1)
    db_session.commit()

    expired = client.get(path).json()
    assert expired["clinical_guidance_available"] is False
    assert expired["actions"] == []
    assert [message["content"] for message in expired["messages"]] == ["I have not completed it"]
    assert any(message.content.endswith(instruction) for message in db_session.query(
        EmergencyConversationMessage,
    ).filter_by(session_id=session_id, speaker="ai"))
    reply = client.post(f"{path}/messages", json={"message": "done"}).json()
    assert reply["current_step_number"] == 1
    assert "No current approved protocol" in reply["ai_reply"]
