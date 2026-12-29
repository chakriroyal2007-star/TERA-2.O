"""Serverless entry point for Vercel deployment."""

import logging
import sys
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

from app.config import ConfigurationError, settings

try:
    settings()
except ConfigurationError as exc:
    logging.getLogger(__name__).error("TERA API is closed: %s", exc)
    app = FastAPI(openapi_url=None)

    @app.middleware("http")
    async def closed_api(request: Request, call_next):
        headers = {"Cache-Control": "no-store"}
        if request.method == "GET" and request.url.path == "/api/v1/public/intake-status":
            return JSONResponse({"state": "preview"}, headers=headers)
        return JSONResponse(
            {"detail": "TERA's API is unavailable. Call 112 for immediate help in India."},
            status_code=503,
            headers=headers,
        )
else:
    from app.main import app
