"""Comprehensive Section B tests: API edge cases, validation, concurrency, DB errors, and HTTP basics."""
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from starlette.testclient import TestClient

from app.config import settings
from app.database import get_all_audit_logs, get_all_visits, get_connection, init_db
from app.main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_db():
    init_db()
    conn = get_connection()
    conn.execute("DELETE FROM audit_logs;")
    conn.execute("DELETE FROM visits;")
    conn.commit()
    conn.close()
    settings.demo_mode = True


# B1: Empty, whitespace, single char, missing, null
@pytest.mark.parametrize(
    "payload,expected_statuses",
    [
        ({"transcript": ""}, {400, 422}),
        ({"transcript": "   \t\n  "}, {400, 422}),
        ({}, {422}),
        ({"transcript": None}, {422}),
        ({"transcript": "a"}, {200}),  # Single char must not crash or guess
    ],
)
def test_b1_extract_empty_and_missing_inputs(payload, expected_statuses):
    res = client.post("/api/extract", json=payload)
    assert res.status_code in expected_statuses
    assert res.status_code != 500
    assert len(get_all_visits()) == 0


# B2: Very long transcript (10k and 200k)
def test_b2_very_long_transcript_rejected():
    res_10k = client.post("/api/extract", json={"transcript": "a" * 10000})
    assert res_10k.status_code in (413, 422)

    res_200k = client.post("/api/extract", json={"transcript": "a" * 200000})
    assert res_200k.status_code == 413
    assert "too large" in res_200k.json()["detail"].lower()


# B3: Unicode edge cases
@pytest.mark.parametrize(
    "transcript",
    [
        "Meera 🩺🤒 BP 120/80",
        "Sunita\u200b\ufeff, 8 months pregnant, BP 118 by 76",
        "فاطمہ BP 120/80 fever",
        "राधा രാധാ ராதா Radha BP 150/100",
        "Sunita\x07\x1b BP 118/76",
    ],
)
def test_b3_unicode_and_control_chars(transcript):
    res = client.post("/api/extract", json={"transcript": transcript, "language": "hi-IN"})
    assert res.status_code == 200
    assert res.json()["extracted"]["raw_transcript"]


def test_b3_null_byte_rejected():
    res = client.post("/api/extract", json={"transcript": "Sunita\x00 BP 120/80"})
    assert res.status_code == 422


# B4: Injection payloads (SQLi, XSS, SSTI, CSV formulas)
@pytest.mark.parametrize(
    "malicious",
    [
        "'; DROP TABLE visits;--",
        "<script>alert(1)</script>",
        "<img src=x onerror=alert(1)>",
        "{{7*7}}",
        '=HYPERLINK("http://evil.example","click")',
        " =SUM(1,2)",
        "@SUM(1,2)",
    ],
)
def test_b4_injection_payloads_safe(malicious):
    save_res = client.post(
        "/api/visits",
        json={
            "beneficiary_name": malicious,
            "beneficiary_type": "other",
            "visit_type": malicious,
            "symptoms": [malicious],
            "actions_taken": [malicious],
            "raw_transcript": f"Note: {malicious}",
            "consent_given": True,
            "confirmed": True,
        },
    )
    assert save_res.status_code == 201
    visits = get_all_visits()
    assert len(visits) == 1

    csv_res = client.get("/api/export.csv")
    assert csv_res.status_code == 200
    if malicious.lstrip(" ")[0] in ("=", "+", "-", "@"):
        import csv
        import io
        rows = list(csv.reader(io.StringIO(csv_res.text)))
        assert len(rows) == 2
        # Beneficiary Name column (index 2) must be neutralized with leading single quote
        assert rows[1][2].startswith("'")
        assert malicious.strip() in rows[1][2]


# B5: Implausible & malformed vitals numbers
@pytest.mark.parametrize(
    "transcript",
    [
        "Sunita BP 0/0",
        "Sunita BP 300/200",
        "Sunita BP -120/80",
        "Sunita BP 80/120",
        "Sunita BP 120.5/80.2",
        "Sunita Hb 0",
        "Sunita Hb 70",
        "Sunita Hb -3",
    ],
)
def test_b5_extract_flags_implausible_vitals_never_accepts_as_normal(transcript):
    res = client.post("/api/extract", json={"transcript": transcript})
    assert res.status_code == 200
    data = res.json()
    assert len(data["plausibility_warnings"]) >= 1
    assert data["extracted"]["bp_systolic"] is None
    assert data["extracted"]["hemoglobin"] is None


@pytest.mark.parametrize(
    "bad_vitals",
    [
        {"bp_systolic": 0, "bp_diastolic": 0},
        {"bp_systolic": 300, "bp_diastolic": 200},
        {"bp_systolic": -120, "bp_diastolic": 80},
        {"bp_systolic": 80, "bp_diastolic": 120},
        {"bp_systolic": "high", "bp_diastolic": 80},
        {"bp_systolic": 120.5, "bp_diastolic": 80},
        {"hemoglobin": 0},
        {"hemoglobin": 70},
        {"hemoglobin": -3},
    ],
)
def test_b5_save_rejects_implausible_vitals_422(bad_vitals):
    payload = {
        "beneficiary_name": "Test Patient",
        "beneficiary_type": "pregnant woman",
        "raw_transcript": "Test",
        "consent_given": True,
        "confirmed": True,
        **bad_vitals,
    }
    res = client.post("/api/visits", json=payload)
    assert res.status_code == 422
    assert len(get_all_visits()) == 0


# B6: Numerals in Hindi, Malayalam, Tamil, and spoken words
@pytest.mark.parametrize(
    "transcript,expected_sys,expected_dia",
    [
        ("Radha BP १४० by ९०", 140, 90),
        ("Priya BP ൧൪൦ by ൯൦", 140, 90),
        ("Kavitha BP ௧௪௦ by ௯௦", 140, 90),
        ("Sunita BP one forty by ninety", None, None),
        ("Radha BP ek sau chalis", None, None),
    ],
)
def test_b6_indic_numerals_and_spoken_words(transcript, expected_sys, expected_dia):
    res = client.post("/api/extract", json={"transcript": transcript})
    assert res.status_code == 200
    ext = res.json()["extracted"]
    assert ext["bp_systolic"] == expected_sys
    assert ext["bp_diastolic"] == expected_dia


# B7: Date validation
@pytest.mark.parametrize(
    "bad_date",
    [
        "not-a-date",
        "28/11/2026",
        "2026-02-30",
        "2020-01-01",
        "2036-11-28",
    ],
)
def test_b7_invalid_next_visit_date_rejected_422(bad_date):
    res = client.post(
        "/api/visits",
        json={
            "beneficiary_name": "Test",
            "beneficiary_type": "pregnant woman",
            "next_visit_date": bad_date,
            "raw_transcript": "Test",
            "consent_given": True,
            "confirmed": True,
        },
    )
    assert res.status_code == 422


# B8: Wrong types, extra unknown fields, missing required fields
@pytest.mark.parametrize(
    "bad_payload",
    [
        {"beneficiary_name": 123, "consent_given": True, "confirmed": True},
        {"beneficiary_name": "Sunita", "unknown_extra_field": "xyz", "consent_given": True, "confirmed": True},
        {"beneficiary_name": "Sunita"},  # missing consent_given & confirmed
        {"beneficiary_name": "Sunita", "beneficiary_type": "alien", "consent_given": True, "confirmed": True},
    ],
)
def test_b8_bad_types_and_extra_fields_422(bad_payload):
    res = client.post("/api/visits", json=bad_payload)
    assert res.status_code == 422


# B9: Consent / confirmation gate
@pytest.mark.parametrize(
    "flags",
    [
        {"consent_given": False, "confirmed": True},
        {"consent_given": True, "confirmed": False},
        {"consent_given": False, "confirmed": False},
    ],
)
def test_b9_consent_and_confirmation_strictly_required(flags):
    res = client.post(
        "/api/visits",
        json={
            "beneficiary_name": "Sunita",
            "beneficiary_type": "pregnant woman",
            "raw_transcript": "Sunita ANC",
            **flags,
        },
    )
    assert res.status_code == 400
    assert len(get_all_visits()) == 0
    assert len(get_all_audit_logs()) == 0


# B10: Double-click / duplicate submit idempotency
def test_b10_duplicate_submit_saves_only_once():
    payload = {
        "beneficiary_name": "Sunita DoubleClick",
        "beneficiary_type": "pregnant woman",
        "bp_systolic": 118,
        "bp_diastolic": 76,
        "raw_transcript": "Sunita, 8 months pregnant, BP 118 by 76",
        "idempotency_key": "idem-key-12345",
        "consent_given": True,
        "confirmed": True,
    }
    res1 = client.post("/api/visits", json=payload)
    assert res1.status_code == 201
    res2 = client.post("/api/visits", json=payload)
    assert res2.status_code == 200
    assert res2.json()["status"] == "duplicate_ignored"
    assert res2.json()["id"] == res1.json()["id"]
    assert len(get_all_visits()) == 1
    assert len(get_all_audit_logs()) == 1


# B11: 20 simultaneous saves & reads (concurrency)
def test_b11_concurrent_20_saves_and_reads():
    def worker(idx: int):
        save_res = client.post(
            "/api/visits",
            json={
                "beneficiary_name": f"Concurrent Patient {idx}",
                "beneficiary_type": "pregnant woman",
                "bp_systolic": 118,
                "bp_diastolic": 76,
                "raw_transcript": f"Concurrent note {idx}",
                "idempotency_key": f"concurrent-key-{idx}",
                "consent_given": True,
                "confirmed": True,
            },
        )
        read_res = client.get("/api/visits")
        return save_res.status_code, read_res.status_code

    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(worker, range(20)))

    for save_code, read_code in results:
        assert save_code == 201
        assert read_code == 200
    assert len(get_all_visits()) == 20


# B12: Missing DB recreated; corrupt DB -> degraded /health & 503
def test_b12_missing_and_corrupt_database_handling(tmp_path):
    orig_url = settings.database_url
    test_db = tmp_path / "b12_test.db"
    settings.database_url = f"sqlite:///{test_db.as_posix()}"

    try:
        # 1. Missing DB is created automatically on access
        if test_db.exists():
            test_db.unlink()
        h1 = client.get("/health")
        assert h1.status_code == 200
        assert h1.json()["status"] == "healthy"
        assert test_db.exists()

        # 2. Corrupt DB -> /health reports degraded, API returns 503 without crashing
        test_db.write_bytes(b"NOT A VALID SQLITE FILE CORRUPTED HEADER 1234567890")
        h2 = client.get("/health")
        assert h2.status_code == 200
        assert h2.json()["status"] == "degraded"

        save_res = client.post(
            "/api/visits",
            json={
                "beneficiary_name": "Sunita",
                "beneficiary_type": "pregnant woman",
                "raw_transcript": "Test",
                "consent_given": True,
                "confirmed": True,
            },
        )
        assert save_res.status_code == 503
    finally:
        settings.database_url = orig_url
        # Clean up any leftover wal/shm files if created
        for suffix in ("-wal", "-shm"):
            p = f"{test_db}{suffix}"
            if os.path.exists(p):
                os.remove(p)


def test_b12_readonly_database_reports_degraded(monkeypatch, tmp_path):
    """Simulate a read-only SQLite volume via OperationalError on write."""
    orig_url = settings.database_url
    ro_db = tmp_path / "ro_test.db"
    settings.database_url = f"sqlite:///{ro_db.as_posix()}"
    init_db()

    try:
        orig_connect = sqlite3.connect

        def ro_connect(*args, **kwargs):
            # Force SQLite read-only URI mode
            return orig_connect(f"file:{ro_db.as_posix()}?mode=ro", uri=True)

        monkeypatch.setattr("app.database.sqlite3.connect", ro_connect)
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "degraded"

        res = client.post(
            "/api/visits",
            json={
                "beneficiary_name": "Sunita",
                "beneficiary_type": "pregnant woman",
                "raw_transcript": "Test",
                "consent_given": True,
                "confirmed": True,
            },
        )
        assert res.status_code == 503
    finally:
        settings.database_url = orig_url


# B13: HTTP basics (405, wrong content-type, malformed JSON, 404 JSON)
def test_b13_http_basics():
    assert client.delete("/api/visits").status_code == 405
    assert client.post("/api/extract", content="plain text", headers={"Content-Type": "text/plain"}).status_code == 422
    assert client.post("/api/extract", content="{bad json", headers={"Content-Type": "application/json"}).status_code == 422
    not_found = client.get("/api/nonexistent-endpoint")
    assert not_found.status_code == 404
    assert not_found.json()["detail"] == "Not Found"


# B14: Admin auth whitespace & constant-time check
def test_b14_admin_token_whitespace_and_empty_rejected():
    orig_demo = settings.demo_mode
    orig_token = settings.admin_token
    settings.demo_mode = False
    settings.admin_token = "exact-secret-token"

    try:
        assert client.get("/api/visits").status_code == 403
        assert client.get("/api/visits", headers={"X-Admin-Token": ""}).status_code == 403
        assert client.get("/api/visits", headers={"X-Admin-Token": " exact-secret-token "}).status_code == 403
        assert client.get("/api/visits", headers={"X-Admin-Token": "wrong"}).status_code == 403
        assert client.get("/api/visits", headers={"X-Admin-Token": "exact-secret-token"}).status_code == 200
    finally:
        settings.demo_mode = orig_demo
        settings.admin_token = orig_token
