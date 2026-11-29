import logging
import os
import platform
import secrets
import sqlite3
import threading
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_app_today_str, settings
from app.database import (
    check_db_health,
    export_visits_to_csv,
    get_all_audit_logs,
    get_all_visits,
    get_due_visits,
    get_flagged_visits,
    init_db,
    save_visit_record,
)
from app.extractor import extract_visit_data
from app.models import MAX_REQUEST_BODY_BYTES, ExtractRequest, ExtractResponse, SaveVisitRequest

logger = logging.getLogger(__name__)


def verify_admin_access(request: Request):
    """Enforces constant-time admin token check unless DEMO_MODE=true is configured."""
    if settings.demo_mode:
        return True

    token = request.headers.get("x-admin-token")
    if token is None:
        auth_header = request.headers.get("authorization")
        if auth_header and auth_header.startswith("Bearer "):
            token = auth_header[len("Bearer "):]
        else:
            token = auth_header

    if not settings.admin_token or not token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Valid X-Admin-Token required or DEMO_MODE must be enabled.",
        )

    if not secrets.compare_digest(token.encode("utf-8"), settings.admin_token.encode("utf-8")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Valid X-Admin-Token required or DEMO_MODE must be enabled.",
        )
    return True


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
        if settings.demo_mode:
            from app.seed import seed_database

            seed_database(force=False)
    except sqlite3.Error as exc:
        logger.error("Database initialization failed on startup: %s", exc)
    yield


app = FastAPI(
    title="ASHA Bol API",
    description="Voice-first health visit recording prototype for ASHA and Anganwadi workers",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Adds defensive HTTP security headers matching the zero-external-assets design."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "worker-src 'self'; "
        "manifest-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )
    return response


@app.middleware("http")
async def enforce_request_size_limit(request: Request, call_next):
    """Rejects oversized payloads before parsing JSON."""
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_REQUEST_BODY_BYTES:
                return JSONResponse(
                    status_code=413,
                    content={
                        "detail": f"Request payload too large (max {MAX_REQUEST_BODY_BYTES} bytes)."
                    },
                )
        except ValueError:
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header."})
    if request.method in ("POST", "PUT", "PATCH"):
        body = await request.body()
        if len(body) > MAX_REQUEST_BODY_BYTES:
            return JSONResponse(
                status_code=413,
                content={"detail": f"Request payload too large (max {MAX_REQUEST_BODY_BYTES} bytes)."},
            )
    return await call_next(request)


@app.exception_handler(sqlite3.Error)
async def sqlite_exception_handler(request: Request, exc: sqlite3.Error):
    """Prevents 500 tracebacks when SQLite is read-only or corrupt."""
    logger.error("Database error during %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database is temporarily unavailable or read-only. Please check storage."},
    )


STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/health")
@app.get("/api/health")
async def health_check():
    """Health status and service capability check."""
    db_ok, db_msg = check_db_health()
    return {
        "status": "healthy" if db_ok else "degraded",
        "app": "ASHA Bol",
        "version": "0.1.0",
        "python_version": platform.python_version(),
        "demo_mode": settings.demo_mode,
        "app_timezone": settings.app_timezone,
        "today_local": get_app_today_str(),
        "database": "ok" if db_ok else f"degraded: {db_msg}",
        "services": {
            "speech": "browser_web_speech",
            "extraction": "gemini" if settings.has_gemini_key else "basic_rule_parser",
            "rules_engine": "deterministic_checklist_v1",
            "gemini_configured": settings.has_gemini_key,
            "gemini_model": settings.gemini_model,
        },
        "disclaimer": "Illustrative checklist, must be validated by a clinician before any real use. This tool does not diagnose.",
        "synthetic_notice": "Demo only: synthetic data, do not enter real patient information.",
    }


EXTRACT_RATE_LIMIT_MAX = settings.rate_limit_per_minute
EXTRACT_RATE_LIMIT_WINDOW_SEC = 60.0
_rate_limit_lock = threading.Lock()
_extract_rate_buckets: dict[str, list[float]] = {}


def reset_extract_rate_limiter() -> None:
    """Clears rate limit buckets (used by tests)."""
    with _rate_limit_lock:
        _extract_rate_buckets.clear()


def _get_rate_limit_client_ip(request: Request) -> str:
    """Resolves client IP, respecting first X-Forwarded-For hop only when TRUST_PROXY_HEADERS=true."""
    if settings.trust_proxy_headers:
        xff = request.headers.get("x-forwarded-for", "").strip()
        if xff:
            first_hop = xff.split(",")[0].strip()
            if first_hop:
                return first_hop
    return request.client.host if request.client else "unknown"


def enforce_extract_rate_limit(request: Request) -> None:
    """Per-IP sliding-window rate limiter protecting Gemini quota."""
    client_ip = _get_rate_limit_client_ip(request)
    limit = max(1, settings.rate_limit_per_minute)
    now = time.monotonic()
    cutoff = now - EXTRACT_RATE_LIMIT_WINDOW_SEC

    with _rate_limit_lock:
        timestamps = [ts for ts in _extract_rate_buckets.get(client_ip, []) if ts > cutoff]
        if len(timestamps) >= limit:
            _extract_rate_buckets[client_ip] = timestamps
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many extraction requests (limit: {limit} per minute). Please wait a moment and try again.",
            )
        timestamps.append(now)
        _extract_rate_buckets[client_ip] = timestamps


@app.post("/api/extract", response_model=ExtractResponse, dependencies=[Depends(enforce_extract_rate_limit)])
async def extract_endpoint(payload: ExtractRequest):
    """Extracts structured fields from spoken/edited note and runs deterministic danger checklist.

    IMPORTANT: This step is purely analytical. NOTHING is saved to the database here.
    """
    if not payload.transcript.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Transcript text cannot be empty.",
        )

    return extract_visit_data(payload.transcript, payload.language)


@app.post("/api/visits", status_code=status.HTTP_201_CREATED)
async def save_visit_endpoint(payload: SaveVisitRequest):
    """Saves a visit record ONLY if consent is given and explicitly confirmed by the worker."""
    if not payload.consent_given:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Consent must be explicitly obtained from the beneficiary before saving.",
        )

    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Visit record must be explicitly reviewed and confirmed before saving.",
        )

    try:
        visit_id, is_duplicate = save_visit_record(payload.model_dump())
        if is_duplicate:
            return JSONResponse(
                status_code=status.HTTP_200_OK,
                content={
                    "status": "duplicate_ignored",
                    "id": visit_id,
                    "message": "Duplicate submission detected; existing confirmed visit retained.",
                    "consent_given": True,
                    "confirmed": True,
                },
            )
        return {
            "status": "saved",
            "id": visit_id,
            "message": "Visit record successfully confirmed and saved to database.",
            "consent_given": True,
            "confirmed": True,
        }
    except sqlite3.Error as exc:
        logger.error("Database write error in save_visit_endpoint: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is read-only or unavailable; visit could not be saved.",
        ) from exc


@app.get("/api/visits", dependencies=[Depends(verify_admin_access)])
async def list_visits():
    """Returns all recorded visits (requires ADMIN_TOKEN or DEMO_MODE=true)."""
    return get_all_visits()


@app.get("/api/visits/flagged", dependencies=[Depends(verify_admin_access)])
async def list_flagged_visits():
    """Returns only visits with active danger flags for supervisor review (requires ADMIN_TOKEN or DEMO_MODE=true)."""
    return get_flagged_visits()


@app.get("/api/visits/due", dependencies=[Depends(verify_admin_access)])
async def list_due_followups():
    """Returns visits where next_visit_date is today or earlier in APP_TIMEZONE (requires ADMIN_TOKEN or DEMO_MODE=true)."""
    return get_due_visits()


@app.get("/api/export.csv", dependencies=[Depends(verify_admin_access)])
@app.get("/api/visits/export", dependencies=[Depends(verify_admin_access)])
async def export_csv_endpoint():
    """Exports all visit records in standard CSV format for offline reporting."""
    csv_content = export_visits_to_csv()
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=asha_bol_visits.csv"},
    )


@app.post("/api/seed", dependencies=[Depends(verify_admin_access)])
async def seed_endpoint():
    """Idempotently populates synthetic demo records when DEMO_MODE=true."""
    if not settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo data seeding is disabled unless DEMO_MODE=true.",
        )
    from app.seed import seed_database

    count = seed_database(only_if_demo_missing=True)
    return {
        "status": "seeded" if count > 0 else "already_seeded",
        "records_seeded": count,
    }


@app.get("/api/audit-logs", dependencies=[Depends(verify_admin_access)])
async def list_audit_logs():
    """Returns immutable audit logs tracking visit creations and consent events (requires ADMIN_TOKEN or DEMO_MODE=true)."""
    return get_all_audit_logs()


@app.get("/manifest.json")
async def serve_manifest():
    """Serves the Web App Manifest from root scope for mobile PWA installability."""
    manifest_file = os.path.join(STATIC_DIR, "manifest.json")
    return FileResponse(manifest_file, media_type="application/manifest+json")


@app.get("/sw.js")
async def serve_service_worker():
    """Serves the offline Service Worker at root scope (/)."""
    sw_file = os.path.join(STATIC_DIR, "sw.js")
    return FileResponse(
        sw_file,
        media_type="application/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@app.get("/")
async def serve_index():
    """Serves the main single page interface."""
    index_file = os.path.join(STATIC_DIR, "index.html")
    return FileResponse(index_file)
