"""Unit and integration tests for ASHA Bol API endpoints and database operations."""
import pytest
from starlette.testclient import TestClient
from app.main import app
from app.database import init_db, get_connection

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_clean_db():
    """Ensure clean database tables for each test."""
    init_db()
    conn = get_connection()
    conn.execute("DELETE FROM audit_logs;")
    conn.execute("DELETE FROM visits;")
    conn.commit()
    conn.close()

def test_extract_endpoint_does_not_save():
    """Verify POST /api/extract extracts fields and flags but saves NOTHING to the database."""
    payload = {
        "transcript": "Sunita, 8 months pregnant, BP 130 by 90, iron tablets given, next visit in two weeks",
        "language": "en-IN"
    }
    response = client.post("/api/extract", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "extracted" in data
    assert data["extracted"]["beneficiary_name"] == "Sunita"
    assert "danger_flags" in data
    assert "engine" in data

    # Verify database has ZERO visits
    visits_res = client.get("/api/visits")
    assert visits_res.status_code == 200
    assert len(visits_res.json()) == 0

    # Verify database has ZERO audit logs
    audit_res = client.get("/api/audit-logs")
    assert audit_res.status_code == 200
    assert len(audit_res.json()) == 0

def test_save_visit_requires_consent():
    """Verify POST /api/visits rejects saving with 400 when consent_given is False."""
    visit_payload = {
        "beneficiary_name": "Sunita",
        "beneficiary_type": "pregnant woman",
        "pregnancy_months": 8,
        "bp_systolic": 130,
        "bp_diastolic": 90,
        "raw_transcript": "Sunita, 8 months pregnant",
        "consent_given": False,  # No consent!
        "confirmed": True
    }
    response = client.post("/api/visits", json=visit_payload)
    assert response.status_code == 400
    assert "Consent must be explicitly obtained" in response.json()["detail"]

    # Verify not saved
    visits_res = client.get("/api/visits")
    assert len(visits_res.json()) == 0

def test_save_visit_requires_confirmation():
    """Verify POST /api/visits rejects saving with 400 when confirmed is False."""
    visit_payload = {
        "beneficiary_name": "Sunita",
        "beneficiary_type": "pregnant woman",
        "raw_transcript": "Sunita, 8 months pregnant",
        "consent_given": True,
        "confirmed": False  # Not confirmed!
    }
    response = client.post("/api/visits", json=visit_payload)
    assert response.status_code == 400
    assert "confirmed before saving" in response.json()["detail"]

def test_save_visit_success_and_audit_logging():
    """Verify successful save creates visit record and immutable audit log entry."""
    visit_payload = {
        "beneficiary_name": "Radha",
        "beneficiary_type": "pregnant woman",
        "bp_systolic": 150,
        "bp_diastolic": 100,
        "symptoms": ["Severe headache", "Blurred vision"],
        "actions_taken": ["Referred to District Hospital"],
        "danger_flags": ["Hypertensive Crisis / Pre-eclampsia Risk"],
        "danger_reasons": ["Blood pressure at or above threshold"],
        "raw_transcript": "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai",
        "language": "hi-IN",
        "consent_given": True,
        "confirmed": True
    }

    # Save
    response = client.post("/api/visits", json=visit_payload)
    assert response.status_code == 201
    save_data = response.json()
    assert save_data["status"] == "saved"
    visit_id = save_data["id"]
    assert visit_id > 0

    # Retrieve all visits
    visits_res = client.get("/api/visits")
    visits = visits_res.json()
    assert len(visits) == 1
    assert visits[0]["beneficiary_name"] == "Radha"
    assert visits[0]["bp_systolic"] == 150
    assert visits[0]["has_danger_signs"] is True

    # Retrieve flagged visits (Supervisor tab)
    flagged_res = client.get("/api/visits/flagged")
    flagged = flagged_res.json()
    assert len(flagged) == 1
    assert flagged[0]["id"] == visit_id

    # Retrieve audit logs
    audit_res = client.get("/api/audit-logs")
    logs = audit_res.json()
    assert len(logs) == 1
    assert logs[0]["action"] == "VISIT_RECORD_CONFIRMED_AND_SAVED"
    assert logs[0]["beneficiary_name"] == "Radha"
    assert logs[0]["consent_given"] == 1
    assert "Radha ka BP" in logs[0]["raw_transcript"]
