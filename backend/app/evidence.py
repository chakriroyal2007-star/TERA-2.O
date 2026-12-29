import io
import uuid
from pathlib import Path
from botocore.exceptions import ClientError
from PIL import Image, UnidentifiedImageError
from fastapi import Query, APIRouter, Depends, UploadFile, File, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from .config import media_storage_is_ephemeral, settings
from .db import get_db
from .models import Evidence
from .public_intake import require_public_intake
from .security import roles, limited, audit
from .workflow import tracked, get_incident, record
from .speech.storage import get_s3 as storage

router = APIRouter(tags=["Private evidence"])
EVIDENCE_IMAGE_FORMATS = ("JPEG", "PNG", "WEBP")


def save_evidence_data(key: str, data: bytes, mime: str):
    config = settings()
    if config.s3_endpoint:
        client = storage()
        if client is None:
            raise HTTPException(503, "Evidence storage is temporarily unavailable. Please retry.")
        try:
            client.put_object(Bucket=config.s3_bucket, Key=key, Body=data, ContentType=mime)
        except Exception as exc:
            raise HTTPException(503, "Evidence storage is temporarily unavailable. Please retry.") from exc
        return
    if media_storage_is_ephemeral():
        raise HTTPException(503, "Photo and audio attachments are unavailable. You can submit your report without them.")
    local_path = Path(config.recordings_dir) / "evidence" / key
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.write_bytes(data)


def get_evidence_stream(key: str):
    config = settings()
    # Keep evidence uploaded in local-storage mode or during earlier S3 outages readable.
    local_path = Path(config.recordings_dir) / "evidence" / key
    if local_path.exists():
        def iter_file():
            with open(local_path, "rb") as f:
                while chunk := f.read(65536):
                    yield chunk
        return iter_file()
    if config.s3_endpoint:
        client = storage()
        if client is None:
            raise HTTPException(503, "Evidence storage is temporarily unavailable. Please retry.")
        try:
            body = client.get_object(Bucket=config.s3_bucket, Key=key)["Body"]
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
                raise HTTPException(404, "Evidence file not found") from exc
            raise HTTPException(503, "Evidence storage is temporarily unavailable. Please retry.") from exc
        except Exception as exc:
            raise HTTPException(503, "Evidence storage is temporarily unavailable. Please retry.") from exc

        def iter_object():
            with body:
                yield from body.iter_chunks()

        return iter_object()
    raise HTTPException(404, "Evidence file not found")


def validate_evidence_payload(file_name: str, content_type: str, data: bytes) -> tuple[bytes, str]:
    if not data or len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "Files must be between 1 byte and 10 MB")
    mime = content_type or "application/octet-stream"
    if mime in ("image/jpeg", "image/png", "image/webp"):
        try:
            Image.MAX_IMAGE_PIXELS = 20000000
            with Image.open(io.BytesIO(data), formats=EVIDENCE_IMAGE_FORMATS) as image:
                image.verify()
            out = io.BytesIO()
            with Image.open(io.BytesIO(data), formats=EVIDENCE_IMAGE_FORMATS) as image:
                image.convert("RGB").save(out, format="JPEG", quality=90)
            data = out.getvalue()
            mime = "image/jpeg"
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ValueError):
            raise HTTPException(422, "Invalid or oversized image")
    elif mime in ("audio/wav", "audio/x-wav") and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        mime = "audio/wav"
    elif mime in ("audio/webm", "video/webm") and data[:4] == b"\x1a\x45\xdf\xa3":
        mime = "audio/webm"
    else:
        raise HTTPException(415, "Upload a JPEG, PNG, WebP image or WAV/WebM audio file")
    return data, mime


@router.post("/public/track/{code}/evidence", status_code=201)
async def upload(code: str, request: Request, file: UploadFile = File(...), db=Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    limited("evidence:" + client_ip, 15, 3600)
    raw = await file.read(10 * 1024 * 1024 + 1)
    i = tracked(db, code, lock=True)
    if i.status in ("closed", "duplicate"):
        raise HTTPException(409, "Incident no longer accepts evidence")
    data, mime = validate_evidence_payload(file.filename or "evidence", file.content_type or "", raw)
    key = f"{i.id}/{uuid.uuid4()}"
    save_evidence_data(key, data, mime)
    e = Evidence(incident_id=i.id, object_key=key, content_type=mime, size=len(data))
    db.add(e)
    db.flush()
    record(db, "evidence.received", i, evidence_id=e.id)
    db.commit()
    return {"id": e.id, "content_type": mime}


@router.post("/public/evidence", status_code=201, dependencies=[Depends(require_public_intake)])
async def upload_standalone_evidence(request: Request, file: UploadFile = File(...), db=Depends(get_db)):
    """Upload photo/audio evidence prior to or alongside incident submission."""
    client_ip = request.client.host if request.client else "unknown"
    limited("evidence-pre:" + client_ip, 15, 3600)
    raw = await file.read(10 * 1024 * 1024 + 1)
    data, mime = validate_evidence_payload(file.filename or "evidence", file.content_type or "", raw)
    temp_id = str(uuid.uuid4())
    key = f"pending/{temp_id}"
    save_evidence_data(key, data, mime)
    db.add(Evidence(id=temp_id, incident_id=None, object_key=key, content_type=mime, size=len(data)))
    db.commit()
    return {
        "id": temp_id,
        "object_key": key,
        "content_type": mime,
        "size": len(data),
        "filename": file.filename or "evidence",
    }


@router.get("/incidents/{id}/evidence")
def evidence(
    id: str,
    user=Depends(roles("admin", "operator", "responder", "hospital")),
    db=Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
):
    get_incident(db, id, user)
    return [
        {"id": e.id, "content_type": e.content_type, "size": e.size, "created_at": e.created_at}
        for e in db.scalars(select(Evidence).where(Evidence.incident_id == id).offset(offset).limit(limit))
    ]


@router.get("/evidence/{id}")
def download(id: str, user=Depends(roles("admin", "operator", "responder", "hospital")), db=Depends(get_db)):
    e = db.get(Evidence, id)
    if not e:
        raise HTTPException(404, "Evidence not found")
    get_incident(db, e.incident_id, user)
    audit(db, "evidence.viewed", e.id, user)
    db.commit()
    chunks = get_evidence_stream(e.object_key)
    return StreamingResponse(
        chunks,
        media_type=e.content_type,
        headers={
            "Content-Disposition": f'inline; filename="evidence-{e.id}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
