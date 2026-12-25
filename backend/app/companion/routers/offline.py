from datetime import timedelta, timezone
from html import escape

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import EmergencyKnowledgeSource, EmergencyProtocol, EmergencyProtocolStep, EmergencyProtocolVersion, now

from ..publication import published_versions

router = APIRouter(prefix="/companion")


@router.get("/offline-guide", response_class=HTMLResponse)
def offline_guide(db: Session = Depends(get_db)):
    """Download a short-lived snapshot of approved English educational text."""
    current = now()
    versions = published_versions().where(
        EmergencyProtocolVersion.protocol_id == EmergencyProtocol.id,
    ).with_only_columns(EmergencyProtocolVersion.id)
    latest_version = versions.order_by(EmergencyProtocolVersion.version_number.desc()).limit(1).correlate(
        EmergencyProtocol,
    ).scalar_subquery()
    rows = db.execute(
        select(EmergencyProtocol, EmergencyProtocolVersion, EmergencyKnowledgeSource)
        .join(EmergencyProtocolVersion, EmergencyProtocolVersion.id == latest_version)
        .join(EmergencyKnowledgeSource, EmergencyKnowledgeSource.id == EmergencyProtocol.trusted_source_id)
        .where(
            EmergencyProtocol.status == "approved",
            EmergencyProtocolVersion.approved_by_id.is_not(None),
            EmergencyProtocolVersion.approved_at.is_not(None),
            EmergencyProtocolVersion.offline_rights_reference.is_not(None),
            EmergencyProtocolVersion.review_due_date > current,
            EmergencyKnowledgeSource.verified.is_(True),
            EmergencyKnowledgeSource.citation_url.is_not(None),
        )
        .order_by(EmergencyProtocol.title, EmergencyProtocol.id)
    ).all()

    entries = []
    expiry = current + timedelta(days=7)
    for protocol, version, source in rows:
        steps = db.scalars(
            select(EmergencyProtocolStep).where(EmergencyProtocolStep.version_id == version.id)
            .order_by(EmergencyProtocolStep.step_number)
        ).all()
        if not steps:
            continue
        expiry = min(expiry, version.review_due_date)
        shown_steps = []
        for step in steps:
            notes = "".join(f"<p>{escape(note)}</p>" for note in (
                step.danger_warning, step.escalation_trigger,
            ) if note)
            shown_steps.append(f"<li><h3>{escape(step.instruction_title)}</h3>"
                               f"<p>{escape(step.instruction_text)}</p>{notes}</li>")
        precautions = "".join(f"<li>{escape(text)}</li>" for text in protocol.contraindications
                              if isinstance(text, str)) if isinstance(protocol.contraindications, list) else ""
        limitations = f"<h3>Precautions</h3><ul>{precautions}</ul>" if precautions else ""
        entries.append(
            f"<section><h2>{escape(protocol.title)}</h2>"
            f"<p>{escape(protocol.summary)}</p>"
            f"<p>Patient group: {escape(protocol.applicable_patient_group)}</p>"
            f"<p>Version {version.version_number}. Source: {escape(source.name)} "
            f"({escape(source.citation_url)}).</p>{limitations}<ol>{''.join(shown_steps)}</ol></section>"
        )
    if not entries:
        raise HTTPException(404, "No approved offline guide is currently available")

    expiry = expiry.astimezone(timezone.utc)
    document = f"""<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>TERA Saathi offline guide</title>
<style>body{{font:1.15rem/1.6 system-ui,sans-serif;max-width:55rem;margin:1.5rem auto;padding:0 1rem}}li,section{{margin-bottom:1rem}}</style>
</head>
<body>
<h1>TERA Saathi offline guide</h1>
<p>Educational material. Follow your emergency dispatcher. Check for updates when online.</p>
<p>Snapshot expires at <time datetime="{expiry.isoformat(timespec="seconds")}">{expiry.strftime("%Y-%m-%d %H:%M UTC")}</time>.</p>
<p id="unavailable">The guide is expired or the device cannot check its expiry. Download a fresh copy when online.</p>
<main hidden>{''.join(entries)}</main>
<script>
const expires = Date.parse(document.querySelector("time").dateTime);
function checkExpiry() {{
  const valid = Date.now() < expires;
  document.querySelector("main").hidden = !valid;
  document.getElementById("unavailable").hidden = valid;
}}
checkExpiry();
window.addEventListener("pageshow", checkExpiry);
document.addEventListener("visibilitychange", checkExpiry);
setInterval(checkExpiry, 1000);
</script>
</body></html>"""
    return HTMLResponse(document, headers={
        "Content-Disposition": 'attachment; filename="tera-saathi-offline-en.html"',
        "Cache-Control": "no-store",
    })
