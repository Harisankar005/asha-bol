import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from app.config import settings

app = FastAPI(
    title="ASHA Bol API",
    description="Voice-first health visit recording prototype for ASHA and Anganwadi workers",
    version="0.1.0",
)

# Static directory path
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")

# Mount static assets (CSS, JS)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/health")
@app.get("/api/health")
async def health_check():
    """Health status and service capability check."""
    return {
        "status": "healthy",
        "app": "ASHA Bol",
        "version": "0.1.0",
        "services": {
            "speech": "browser_web_speech",
            "extraction": "gemini" if settings.has_gemini_key else "basic_rule_parser",
            "gemini_configured": settings.has_gemini_key,
        },
        "disclaimer": "Illustrative checklist, must be validated by a clinician before any real use. This tool does not diagnose.",
    }

@app.get("/")
async def serve_index():
    """Serves the main single page interface."""
    index_file = os.path.join(STATIC_DIR, "index.html")
    return FileResponse(index_file)
