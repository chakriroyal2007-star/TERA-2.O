from datetime import timedelta

from app.db import SessionLocal
from app.models import EmergencyKnowledgeSource, EmergencyProtocol, EmergencyProtocolStep, EmergencyProtocolVersion, now


def test_offline_guide_requires_explicit_rights_and_current_review(client, authenticated):
    endpoint = "/api/v1/companion/offline-guide"
    protocol_id = "fixture-offline-guide"
    admin = authenticated("admin")
    decision = {
        "decision": "approved", "reviewer_medical_qualification": "Fixture qualification",
        "comments": "Synthetic approved content",
    }
    review = f"/api/v1/companion/protocols/{protocol_id}/review"
    with SessionLocal() as db:
        source = EmergencyKnowledgeSource(
            name="Fixture source", organization="Fixture", verified=True,
            citation_url="https://example.org/reference",
        )
        db.add(source)
        db.flush()
        db.add(EmergencyProtocol(
            id=protocol_id, category="fixture", subtype="fixture", title="Synthetic <test>",
            summary="Fixture summary", trusted_source_id=source.id, status="draft",
            contraindications=["Fixture precaution"],
        ))
        db.flush()
        version = EmergencyProtocolVersion(protocol_id=protocol_id)
        db.add(version)
        db.flush()
        db.add(EmergencyProtocolStep(
            version_id=version.id, step_number=1, instruction_title="Test",
            instruction_text="Fixture text", expected_action="Fixture action",
            danger_warning="Fixture warning",
        ))
        db.commit()
        version_id = version.id

    assert client.get(endpoint).status_code == 404
    assert admin.post(review, json=decision).status_code == 200
    assert client.get(endpoint).status_code == 404
    rights = {"offline_rights_reference": "Fixture permission"}
    assert admin.post(review, json={**decision, **rights}).status_code == 422
    expires = now() + timedelta(days=1)
    approved = admin.post(review, json={**decision, **rights, "review_due_date": expires.isoformat()})
    assert approved.status_code == 200, approved.text
    download = client.get(endpoint)
    assert download.status_code == 200, download.text
    assert download.headers["content-disposition"].startswith("attachment")
    assert download.headers["cache-control"] == "no-store"
    assert expires.isoformat(timespec="seconds") in download.text
    assert "Synthetic &lt;test&gt;" in download.text
    assert "Fixture precaution" in download.text
    assert "Fixture warning" in download.text
    assert "Fixture permission" not in download.text

    with SessionLocal() as db:
        db.get(EmergencyProtocolVersion, version_id).review_due_date = now() - timedelta(seconds=1)
        db.commit()
    assert client.get(endpoint).status_code == 404
