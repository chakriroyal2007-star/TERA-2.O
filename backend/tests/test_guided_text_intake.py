from conftest import report, verify


def test_guided_text_is_saved_without_creating_a_voice_recording(client, staff, authenticated):
    source = "Twenty people were involved in a collision. Ten people are safe."
    extracted = client.post("/api/v1/voice/extract", json={"transcript": source, "language": "en"})
    assert extracted.status_code == 200, extracted.text
    fields = extracted.json()
    assert fields["assistance_needed"] == 10
    incident_id, tracking_code = report(
        client, category="road_collision", description=source, casualties_count=10,
        guided_text_source="typed", guided_source_text=source, confirmed_extraction=fields,
    )
    operator = authenticated("operator")
    verify(operator, incident_id)
    details = operator.get(f"/api/v1/incidents/{incident_id}/voice")
    assert details.status_code == 200, details.text
    guided = details.json()
    assert guided == {"has_voice": False, "guided_intake": {
        "source": "typed", "text": source, "total_people": 20, "safe_people": 10, "assistance_needed": 10,
    }}
    assert "guided_intake" not in client.get(f"/api/v1/public/track/{tracking_code}").json()


def test_guided_text_can_submit_without_working_extraction(client, staff, authenticated):
    source = "Synthetic typed fallback statement with unknown patient count."
    incident_id, _ = report(client, description=source, guided_text_source="typed",
                            guided_source_text=source, casualties_count=None)
    operator = authenticated("operator")
    assert operator.get(f"/api/v1/incidents/{incident_id}/voice").json()["guided_intake"] == {
        "source": "typed", "text": source, "total_people": None, "safe_people": None, "assistance_needed": None,
    }


def test_guided_text_fields_cannot_be_mislabeled_as_a_voice_recording(client):
    base = {"category": "medical", "description": "Synthetic guided fallback report", "address": "Synthetic location"}
    assert client.post("/api/v1/incidents", json={**base, "guided_text_source": "typed"}).status_code == 422
    assert client.post("/api/v1/incidents", json={
        **base, "guided_text_source": "typed", "guided_source_text": base["description"], "recording_id": "fixture",
    }).status_code == 422
