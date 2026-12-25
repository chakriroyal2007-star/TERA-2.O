from datetime import timedelta

from app.db import SessionLocal
from app.models import ClinicalVideo, User, now
from app.security import passwords


def test_video_publication_requires_independent_current_review(client, authenticated, staff):
    with SessionLocal() as db:
        db.add(User(
            email="reviewer@example.com", name="Fixture reviewer", role="admin",
            organization_id=staff["organization"], verified=True,
            password_hash=passwords.hash("test-passphrase-123"),
        ))
        db.commit()

    inbox = "/api/v1/companion/video-reviews"
    catalog = "/api/v1/companion/videos"
    author = authenticated("admin")
    reviewer = authenticated("reviewer")
    operator = authenticated("operator")
    draft = {
        "slug": "fixture-video", "version": 1, "language": "en",
        "title": "Review fixture", "summary": "Synthetic test record",
        "youtube_id": "abcdefghijk", "source_url": "https://example.org/source",
    }
    assert operator.post(inbox, json=draft).status_code == 403
    created = author.post(inbox, json=draft)
    assert created.status_code == 201, created.text
    video_id = created.json()["id"]
    assert author.post(inbox, json=draft).status_code == 409
    assert client.get(catalog).json() == {"videos": []}
    assert client.get(f"{catalog}/{video_id}").status_code == 404

    decision = {
        "decision": "approved", "qualification": "Synthetic qualification",
        "review_due_at": (now() + timedelta(days=1)).isoformat(),
    }
    assert author.post(f"{inbox}/{video_id}", json=decision).status_code == 403
    assert reviewer.post(f"{inbox}/{video_id}", json=decision).status_code == 200
    listed = client.get(f"{catalog}?language=en").json()["videos"]
    assert [video["video_id"] for video in listed] == [video_id]
    assert client.get(f"{catalog}/{video_id}").status_code == 200
    assert client.get(f"{catalog}?language=te").json() == {"videos": []}

    with SessionLocal() as db:
        video = db.get(ClinicalVideo, video_id)
        video.reviewed_at = now() - timedelta(days=2)
        video.review_due_at = now() - timedelta(days=1)
        db.commit()
    assert client.get(f"{catalog}/{video_id}").status_code == 404
    assert client.get(catalog).json() == {"videos": []}

    assert reviewer.post(f"{inbox}/{video_id}", json={
        "decision": "retired", "qualification": "Synthetic qualification",
    }).status_code == 200
    assert client.get(f"{catalog}/{video_id}").status_code == 404
