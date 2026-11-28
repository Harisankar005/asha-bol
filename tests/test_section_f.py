"""Section F tests: Security headers, CORS, PII-free INFO logging, audit-log immutability, and ignore files."""
import logging
import os

from starlette.testclient import TestClient

from app.config import settings
from app.database import get_connection, init_db
from app.main import app

BASE_DIR = os.path.dirname(os.path.dirname(__file__))
client = TestClient(app)


def test_f2_env_and_db_in_gitignore_and_dockerignore():
    for fname in (".gitignore", ".dockerignore"):
        text = open(os.path.join(BASE_DIR, fname), encoding="utf-8").read()
        assert ".env" in text, f".env missing from {fname}"
        assert "*.db" in text, f"*.db missing from {fname}"


def test_f3_info_logs_contain_no_pii_or_transcripts(caplog):
    init_db()
    conn = get_connection()
    conn.execute("DELETE FROM audit_logs;")
    conn.execute("DELETE FROM visits;")
    conn.commit()
    conn.close()
    settings.demo_mode = True

    secret_name = "SunitaSecretName"
    secret_phone = "9876543210"
    secret_transcript = f"{secret_name}, phone {secret_phone}, 8 months pregnant, BP 118 by 76"

    with caplog.at_level(logging.INFO, logger="app"):
        ext = client.post("/api/extract", json={"transcript": secret_transcript, "language": "en-IN"})
        assert ext.status_code == 200
        save = client.post(
            "/api/visits",
            json={
                **ext.json()["extracted"],
                "consent_given": True,
                "confirmed": True,
            },
        )
        assert save.status_code == 201

    all_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert secret_name not in all_logs
    assert secret_phone not in all_logs
    assert secret_transcript not in all_logs


def test_f4_security_headers_and_strict_csp():
    for path in ("/", "/health"):
        res = client.get(path)
        assert res.status_code == 200
        assert res.headers.get("x-content-type-options") == "nosniff"
        assert res.headers.get("referrer-policy") == "no-referrer"
        assert res.headers.get("x-frame-options") == "DENY"
        csp = res.headers.get("content-security-policy", "")
        assert "default-src 'self'" in csp
        assert "script-src 'self'" in csp
        assert "style-src 'self'" in csp
        assert "unsafe-inline" not in csp


def test_f5_cors_restrictive_by_default():
    res = client.get("/health", headers={"Origin": "https://evil.example"})
    assert res.status_code == 200
    assert "access-control-allow-origin" not in {k.lower() for k in res.headers.keys()}


def test_f6_audit_log_is_immutable():
    settings.demo_mode = True
    # No HTTP mutation methods allowed on audit logs
    for method in ("put", "patch", "delete"):
        r1 = getattr(client, method)("/api/audit-logs")
        r2 = getattr(client, method)("/api/audit-logs/1")
        assert r1.status_code in (404, 405)
        assert r2.status_code in (404, 405)

    # Static check: no UPDATE or DELETE on audit_logs anywhere in app/
    app_dir = os.path.join(BASE_DIR, "app")
    for root, _, files in os.walk(app_dir):
        for fname in files:
            if fname.endswith(".py"):
                content = open(os.path.join(root, fname), encoding="utf-8").read().lower()
                assert "update audit_logs" not in content
                assert "delete from audit_logs" not in content
