import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, status, Request, Depends, Response
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from typing import List, Dict, Any
from datetime import datetime, timezone

from app.config import settings, get_app_today_str
from app.database import (
    init_db,
    save_visit_record,
    get_all_visits,
    get_flagged_visits,
    get_due_visits,
    get_all_audit_logs,
    export_visits_to_csv,
)
from app.models import ExtractRequest, SaveVisitRequest, ExtractResponse
from app.extractor import extract_visit_data

def verify_admin_access(request: Request):
    """Enforces admin token check unless DEMO_MODE=true is configured."""
    if settings.demo_mode:
        return True

    token = request.headers.get("x-admin-token") or request.headers.get("authorization")
    if token and token.startswith("Bearer "):
        token = token.replace("Bearer ", "").strip()

    if not settings.admin_token or token != settings.admin_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted: Valid X-Admin-Token required or DEMO_MODE must be enabled."
        )
    return True

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize SQLite database schema on startup
    init_db()
    # Auto-seed realistic synthetic visits if in DEMO_MODE and DB is empty
    if settings.demo_mode:
        from app.seed import seed_database
        seed_database(force=False)
    yield

app = FastAPI(
    title="ASHA Bol API",
    description="Voice-first health visit recording prototype for ASHA and Anganwadi workers",
    version="0.1.0",
    lifespan=lifespan,
)

# Static directory path
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/health")
@app.get("/api/health")
async def health_check():
    """Health status and service capability check."""
    return {
        "status": "healthy",
        "app": "ASHA Bol",
        "version": "0.1.0",
        "demo_mode": settings.demo_mode,
        "app_timezone": settings.app_timezone,
        "today_local": get_app_today_str(),
        "services": {
            "speech": "browser_web_speech",
            "extraction": "gemini" if settings.has_gemini_key else "basic_rule_parser",
            "gemini_configured": settings.has_gemini_key,
            "gemini_model": settings.gemini_model,
        },
        "disclaimer": "Illustrative checklist, must be validated by a clinician before any real use. This tool does not diagnose.",
        "synthetic_notice": "Demo only: synthetic data, do not enter real patient information.",
    }

@app.post("/api/extract", response_model=ExtractResponse)
async def extract_endpoint(payload: ExtractRequest):
    """Extracts structured fields from spoken/edited note and runs deterministic danger checklist.
    
    IMPORTANT: This step is purely analytical. NOTHING is saved to the database here.
    """
    if not payload.transcript.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Transcript text cannot be empty."
        )

    result = extract_visit_data(payload.transcript, payload.language)
    return result

@app.post("/api/visits", status_code=status.HTTP_201_CREATED)
async def save_visit_endpoint(payload: SaveVisitRequest):
    """Saves a visit record ONLY if consent is given and explicitly confirmed by the worker."""
    if not payload.consent_given:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Consent must be explicitly obtained from the beneficiary before saving."
        )

    if not payload.confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Visit record must be explicitly reviewed and confirmed before saving."
        )

    try:
        visit_id = save_visit_record(payload.model_dump())
        return {
            "status": "saved",
            "id": visit_id,
            "message": "Visit record successfully confirmed and saved to database.",
            "consent_given": True,
            "confirmed": True
        }
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to persist visit: {str(e)}"
        )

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
        headers={
            "Content-Disposition": "attachment; filename=asha_bol_visits.csv"
        }
    )

@app.post("/api/seed", dependencies=[Depends(verify_admin_access)])
async def seed_endpoint():
    """Idempotently populates synthetic demo records when DEMO_MODE=true."""
    if not settings.demo_mode:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo data seeding is disabled unless DEMO_MODE=true."
        )
    from app.seed import seed_database
    count = seed_database(only_if_demo_missing=True)
    return {
        "status": "seeded" if count > 0 else "already_seeded",
        "records_seeded": count
    }

@app.get("/api/audit-logs", dependencies=[Depends(verify_admin_access)])
async def list_audit_logs():
    """Returns immutable audit logs tracking visit creations and consent events (requires ADMIN_TOKEN or DEMO_MODE=true)."""
    return get_all_audit_logs()

@app.get("/")
async def serve_index():
    """Serves the main single page interface."""
    index_file = os.path.join(STATIC_DIR, "index.html")
    return FileResponse(index_file)
