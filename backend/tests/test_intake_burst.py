import asyncio
from time import perf_counter

import httpx
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import Incident


def test_one_hundred_concurrent_reports_preserve_acknowledged_cases(tmp_path, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings(), "recordings_dir", str(tmp_path))

    async def post_report(client, index):
        start = perf_counter()
        response = await client.post("/api/v1/public/incidents", json={
            "category": "other",
            "address": f"Isolated load drill, entrance {index}",
            "description": "Synthetic intake performance drill",
            "idempotency_key": f"load-drill-key-{index:04d}",
        })
        return response, perf_counter() - start

    async def burst():
        # Separate synthetic caller networks exercise configured per-IP limits.
        clients = [
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app, client=(f"192.0.2.{i}", 45000)),
                              base_url="http://testserver")
            for i in range(1, 11)
        ]
        try:
            started = perf_counter()
            results = await asyncio.gather(*(post_report(clients[i % len(clients)], i) for i in range(100)))
            return results, perf_counter() - started
        finally:
            await asyncio.gather(*(client.aclose() for client in clients))

    results, elapsed = asyncio.run(burst())
    failures = [(response.status_code, response.text) for response, _ in results if response.status_code != 201]
    assert not failures, failures[:5]
    acknowledged = {(response.json()["id"], response.json()["case_id"]) for response, _ in results}
    assert len(acknowledged) == 100
    with SessionLocal() as db:
        rows = set(db.execute(select(Incident.id, Incident.case_id)))
    assert acknowledged == rows
    durations = sorted(duration for _, duration in results)
    print(f"100/100 acknowledged and persisted; elapsed={elapsed:.3f}s; p95={durations[94]:.3f}s")
