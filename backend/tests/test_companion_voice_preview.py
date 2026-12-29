from app.speech.provider import TranscriptionResult
from conftest import report


def test_companion_uses_the_configured_transcriber(client, monkeypatch):
    class LocalRecognizer:
        async def transcribe(self, audio, mime_type, language):
            assert audio == b"test recording"
            assert mime_type == "audio/webm"
            assert language == "hi"
            return TranscriptionResult(text="A new update", detected_language="hi", provider="local-whisper")

    monkeypatch.setattr("app.companion.routers.media.get_speech_provider", LocalRecognizer)
    response = client.post(
        "/api/v1/companion/transcribe",
        files={"file": ("update.webm", b"test recording", "audio/webm")},
        data={"language": "hi"},
    )
    assert response.status_code == 200, response.text
    assert response.json() == {
        "transcript": "A new update", "language_code": "hi", "provider": "local-whisper",
    }


def test_companion_uses_report_details_and_does_not_repeat_answered_questions(client):
    _, tracking_code = report(client, category="road_collision", address="East Gate")
    start = "/api/v1/companion/start"
    path = "/api/v1/companion/chat"
    opened = client.post(start, json={"tracking_code": tracking_code}).json()
    assert opened["case_details"]["location"] == "East Gate"
    assert opened["incident"]["category"] == "road_collision"
    assert opened["follow_up_question"].startswith("How many")

    session_id = opened["session_id"]
    def send(message, language="en"):
        response = client.post(path, json={"session_id": session_id, "message": message, "language": language})
        assert response.status_code == 200, response.text
        return response.json()

    answer = send("3")
    assert answer["case_details"]["assistance_needed"] == 3
    assert "hazards" in answer["follow_up_question"]
    for language in ("te", "hi", "ta", "kn", "ml"):
        resumed = client.post(start, json={"tracking_code": tracking_code, "language": language}).json()
        assert resumed["language"] == language
        assert resumed["session_id"] == session_id
        assert resumed["follow_up_question"] and resumed["follow_up_question"] != answer["follow_up_question"]
        assert resumed["case_details"]["assistance_needed"] == 3
    update = send("There is smoke near the entrance.")
    assert update["case_details"]["hazards"] == "Smoke reported"
    assert update["case_details"]["assistance_needed"] == 3
    assert update["follow_up_question"] == ""
    assert send("I am waiting near the entrance.")["follow_up_question"] == ""


def test_companion_does_not_show_unreviewed_content_and_refreshes_video_on_language_change(client, monkeypatch, staff):
    from datetime import timedelta
    from app.config import settings
    from app.db import SessionLocal
    from app.models import ClinicalVideo, EmergencyAssistanceSession, EmergencyConversationMessage, now

    incident, tracking_code = report(client, casualties_count=2)
    with SessionLocal() as db:
        session = EmergencyAssistanceSession(incident_id=incident, channel="web_voice", selected_language="en",
                                             current_step_number=1, context_json={"video": {"id": "unreviewed"}})
        db.add(session)
        db.flush()
        db.add(EmergencyConversationMessage(session_id=session.id, speaker="ai", language="en",
                                            content="Unreviewed fixture", step_number=1))
        video = ClinicalVideo(slug="medical", version=1, language="hi", title="Reviewed fixture",
                              summary="Synthetic test record", youtube_id="abcdefghijk",
                              source_url="https://example.org/source", author_id=staff["admin"],
                              reviewer_id=staff["operator"], reviewer_qualification="Fixture",
                              approval_state="approved", reviewed_at=now(), review_due_at=now() + timedelta(days=1))
        db.add(video)
        db.commit()
        video_id = video.id

    monkeypatch.setattr(settings(), "environment", "production")
    start = "/api/v1/companion/start"
    opened = client.post(start, json={"tracking_code": tracking_code}).json()
    assert opened["guidance"] is None
    assert opened["video"] is None
    assert opened["messages"] == []
    hindi = client.post(start, json={"tracking_code": tracking_code, "language": "hi"}).json()
    assert hindi["video"]["video_id"] == video_id
    assert hindi["video"]["embed_url"].startswith("https://www.youtube-nocookie.com/embed/")
    assert client.post(start, json={"tracking_code": tracking_code, "language": "ta"}).json()["video"] is None
    guidance = client.get("/api/v1/companion/guidance/cpr?patient_group=adult").json()
    assert len(guidance["steps"]) == 1
    assert guidance["video_url"] is None



def test_no_incident_allows_training_questions_and_remembers_age(client):
    _, code = report(client, category="other", description="Nothing happened.")
    start = "/api/v1/companion/start"
    opened = client.post(start, json={"tracking_code": code}).json()
    assert "there's no emergency" in opened["message"].lower()
    assert opened["follow_up_question"] == ""
    assert opened["guidance"] is None

    def send(message, language="en"):
        result = client.post("/api/v1/companion/chat", json={
            "session_id": opened["session_id"], "message": message, "language": language,
        })
        assert result.status_code == 200, result.text
        return result.json()

    question = send("How do I do CPR?")
    assert "adult" in question["follow_up_question"]
    assert question["video"] is None
    child = send("a child")
    assert child["video"]["video_id"] == "education-0aV9NS0ogiM"
    adult = send("What about CPR for an adult?")
    assert adult["video"]["video_id"] == "education-zuJkRpJ7Fxg"
    restored = client.post(start, json={"tracking_code": code}).json()
    assert restored["video"] == adult["video"]
    assert send("What about a child?")["video"]["video_id"] == "education-0aV9NS0ogiM"
    assert send("How do I help a choking baby?")["video"]["video_id"] == "education-oswDpwzbAV8"
    fire = send("आग कैसे बुझाएं", "hi")
    assert fire["video"]["video_id"] == "education-27SLfyoFuRE"
    assert fire["video"]["language"] == "en"
    assert "जानकारी" in fire["message"]
    assert send("no nothing")["follow_up_question"] == ""


def test_nothing_in_an_active_report_does_not_clear_the_case(client):
    _, code = report(client, category="road_collision", description="A road collision occurred.")
    opened = client.post("/api/v1/companion/start", json={"tracking_code": code}).json()
    result = client.post("/api/v1/companion/chat", json={
        "session_id": opened["session_id"], "message": "nothing",
    }).json()
    assert result["incident"]["category"] == "road_collision"
    assert result["guidance"]["topic"] == "road_collision"



def test_breathing_conversation_answers_short_followups_and_remembers_answers(client):
    _, code = report(client, category="other", description="Nothing happened.")
    start = "/api/v1/companion/start"
    opened = client.post(start, json={"tracking_code": code}).json()

    def send(message):
        response = client.post("/api/v1/companion/chat", json={
            "session_id": opened["session_id"], "message": message,
        })
        assert response.status_code == 200, response.text
        return response.json()

    reported = send("they were unable to breath")
    assert "call 112" in reported["message"]
    assert "responding to you" in reported["follow_up_question"]
    assert reported["video"] is None
    assert "call 112" in send("what to do")["message"]
    assert "Occasional gasps" in send("no how to identify")["message"]
    assert "only gasping" in send("no")["follow_up_question"]
    reopened = client.post(start, json={"tracking_code": code}).json()
    assert "only gasping" in reopened["follow_up_question"]
    assert "start CPR" in send("only gasping")["message"]
    assert send("they are breathing normally now")["follow_up_question"] == ""
    assert client.post(start, json={"tracking_code": code}).json()["guidance"]["topic"] == "general"
