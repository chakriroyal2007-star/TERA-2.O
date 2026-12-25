import pytest

from app.speech.intelligence import extract_locally


@pytest.mark.parametrize(("transcript", "language", "counts"), [
    ("20 people accidented. 10 were safe.", "en", (20, 10, None, 10, False)),
    ("Twenty people got into an accident. Ten of them are safe. Three injured.", "en", (20, 10, 3, 10, False)),
    ("20 people involved. 10 were safe. 12 were injured.", "en", (20, 10, 12, None, True)),
    ("20 people involved. 10 were safe. 4 are missing.", "en", (20, 10, None, None, False)),
    ("20 people involved. 10 were self.", "en", (20, None, None, None, False)),
    ("20 people involved. 20 are safe.", "en", (20, 20, None, 0, False)),
    ("20 people involved. 4 of them need medical help.", "en", (20, None, None, 4, False)),
    ("कुल बीस लोग। दस लोग सुरक्षित हैं। तीन घायल हैं।", "hi", (20, 10, 3, 10, False)),
    ("మొత్తం ఇరవై మంది. పది మంది సురక్షితంగా ఉన్నారు. ముగ్గురు గాయపడ్డారు.", "te", (20, 10, 3, 10, False)),
])
def test_local_transcript_counts(transcript, language, counts):
    result = extract_locally(transcript, language)
    assert (
        result.total_people,
        result.safe_people,
        result.injured_people,
        result.assistance_needed,
        result.counts_unclear,
    ) == counts
    assert result.description == transcript


def test_local_report_fills_explicit_location_and_request():
    result = extract_locally(
        "A car crashed near Maple Bridge, 20 people were involved, 10 are safe, please send an ambulance.",
        "en",
    )
    assert result.category == "road_collision"
    assert result.location_text == "Maple Bridge"
    assert result.requested_assistance == ["Ambulance"]
    assert result.severity == "high"
    assert result.injured_people is None


@pytest.mark.parametrize("total,safe", [(20, 10), (13, 4), (26, 26)])
def test_transcription_ambiguity_requires_confirmation_before_subtraction(total, safe):
    original = f"{total} people accidneted {safe} were self"
    initial = extract_locally(original, "en")
    assert initial.total_people == total
    assert initial.safe_count_to_confirm == safe
    assert initial.safe_people is None
    assert initial.assistance_needed is None
    assert initial.source_transcript == original

    corrected = extract_locally(f"{original}\nCorrection: {safe} people are safe.", "en")
    assert corrected.safe_people == safe
    assert corrected.safe_count_to_confirm is None
    assert corrected.assistance_needed == total - safe


def test_self_transport_does_not_mean_safe():
    result = extract_locally("20 people were in a crash. 10 were self-transported to hospital.", "en")
    assert result.safe_people is None
    assert result.safe_count_to_confirm is None
    assert result.assistance_needed is None


def test_provider_cannot_assume_that_self_means_safe(monkeypatch):
    import asyncio
    import json
    from unittest.mock import AsyncMock

    import httpx
    from app.config import settings
    from app.speech.intelligence import extract_context

    monkeypatch.setattr(settings(), "testing", False)
    monkeypatch.setattr(settings(), "openrouter_api_key", "synthetic-extraction-test")
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.post.return_value = httpx.Response(
        200,
        request=httpx.Request("POST", "https://provider.invalid/test"),
        json={"choices": [{"message": {"content": json.dumps({
            "title": "Synthetic crash",
            "category": "road_collision",
            "description": "Synthetic crash report",
            "location_text": "",
            "total_people": 20,
            "safe_people": 10,
            "assistance_needed": 10,
        })}}]},
    )
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: client)

    original = "20 people accidneted 10 were self"
    result = asyncio.run(extract_context(original, "en"))
    assert result.safe_count_to_confirm == 10
    assert result.safe_people is None
    assert result.assistance_needed is None
    assert result.source_transcript == original

    corrected = asyncio.run(extract_context(f"{original}\nCorrection: 7 people are safe.", "en"))
    assert corrected.safe_count_to_confirm is None
    assert corrected.safe_people == 7
    assert corrected.assistance_needed == 13
