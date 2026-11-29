"""Verification tests for Section A: Deployment readiness, pinning, line endings, timezone fallback, and closed mode."""
import logging
import os
import re

from starlette.testclient import TestClient

from app.config import get_app_tz, settings
from app.main import app

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
client = TestClient(app)


def test_a7_no_crlf_in_docker_or_scripts():
    """Verify shell scripts, Dockerfile, and YAML files use LF line endings."""
    targets = [
        os.path.join(BASE_DIR, "Dockerfile"),
        os.path.join(BASE_DIR, "docker-compose.yml"),
        os.path.join(BASE_DIR, "scripts", "verify_clean_start.sh"),
        os.path.join(BASE_DIR, ".github", "workflows", "verify.yml"),
    ]
    for path in targets:
        with open(path, "rb") as f:
            raw = f.read()
        assert b"\r\n" not in raw, f"CRLF detected in {path}"


def test_a9_requirements_all_pinned():
    """Verify every package in requirements.txt uses exact == version pinning."""
    req_path = os.path.join(BASE_DIR, "requirements.txt")
    lines = [
        line.strip()
        for line in open(req_path, encoding="utf-8").read().splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert len(lines) > 0
    for line in lines:
        assert "==" in line, f"Unpinned dependency in requirements.txt: {line}"


def test_a10_dockerignore_excludes_sensitive_and_dev_paths():
    """Verify .dockerignore excludes .git, tests, data, __pycache__, .env, and local DBs."""
    di_path = os.path.join(BASE_DIR, ".dockerignore")
    assert os.path.exists(di_path)
    entries = {line.strip() for line in open(di_path, encoding="utf-8").read().splitlines() if line.strip()}
    for required in (".git", "tests", "data", "__pycache__", ".env", "*.db"):
        assert required in entries, f"Missing {required} in .dockerignore"


def test_a11_frontend_has_no_external_urls():
    """Verify frontend HTML/CSS/JS/JSON/SVG assets have zero external CDN, font, or API URLs."""
    static_dir = os.path.join(BASE_DIR, "app", "static")
    text_exts = (".html", ".css", ".js", ".json", ".svg", ".txt")
    for root, _, files in os.walk(static_dir):
        for fname in files:
            if not fname.lower().endswith(text_exts):
                continue
            fpath = os.path.join(root, fname)
            content = open(fpath, encoding="utf-8").read()
            urls = re.findall(r"https?://[^\s'\"<>]+", content)
            # Only the inline SVG favicon/icon xmlns URI is permitted
            external = [u for u in urls if not u.startswith("http://www.w3.org/2000/svg")]
            assert external == [], f"External URLs found in {fpath}: {external}"


def test_a13_invalid_timezone_logs_warning_and_falls_back(caplog):
    """Verify invalid APP_TIMEZONE falls back to Asia/Kolkata with a logged warning."""
    original_tz = settings.app_timezone
    settings.app_timezone = "Invalid/NonExistent_Zone"
    try:
        with caplog.at_level(logging.WARNING, logger="app.config"):
            tz = get_app_tz()
        assert str(tz) == "Asia/Kolkata"
        assert any("Invalid APP_TIMEZONE" in rec.message for rec in caplog.records)
    finally:
        settings.app_timezone = original_tz


def test_a14_demo_false_no_admin_token_locks_protected_endpoints():
    """Verify DEMO_MODE=false without ADMIN_TOKEN blocks admin endpoints (403) while keeping / and /health up."""
    orig_demo = settings.demo_mode
    orig_token = settings.admin_token
    settings.demo_mode = False
    settings.admin_token = ""

    try:
        assert client.get("/health").status_code == 200
        assert client.get("/").status_code == 200

        for endpoint in (
            "/api/visits",
            "/api/visits/flagged",
            "/api/visits/due",
            "/api/export.csv",
            "/api/audit-logs",
        ):
            res = client.get(endpoint)
            assert res.status_code == 403, f"Expected 403 for {endpoint}, got {res.status_code}"

        seed_res = client.post("/api/seed")
        assert seed_res.status_code == 403
    finally:
        settings.demo_mode = orig_demo
        settings.admin_token = orig_token
