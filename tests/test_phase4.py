"""Unit and integration tests for Phase 4: Visits list, due follow-ups, CSV export and seed script."""
import pytest
from starlette.testclient import TestClient
from datetime import datetime, timezone
from app.main import app
from app.database import init_db, get_connection, get_all_visits
from app.seed import seed_database
from app.config import settings

client = TestClient(app)

@pytest.fixture(autouse=True)
def clean_db():
    """Ensure clean database before each test."""
    init_db()
    conn = get_connection()
    conn.execute("DELETE FROM audit_logs;")
    conn.execute("DELETE FROM visits;")
    conn.commit()
    conn.close()
    settings.demo_mode = True

def test_seed_database_records():
    """Verify seed script populates 7 records, including 3 danger cases and 2 due follow-ups."""
    count = seed_database(force=True)
    assert count == 7

    visits = get_all_visits()
    assert len(visits) == 7

    # Check danger cases (should be 3)
    flagged = [v for v in visits if v["has_danger_signs"]]
    assert len(flagged) == 3

    # Check due follow-ups (next_visit_date <= today)
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    due_visits = [v for v in visits if v.get("next_visit_date") and v["next_visit_date"] <= today_str]
    assert len(due_visits) >= 2

    # Check that all names contain "(Synthetic)"
    for v in visits:
        assert "(Synthetic)" in v["beneficiary_name"]

def test_due_followups_endpoint():
    """Verify GET /api/visits/due returns only overdue or due today visits."""
    seed_database(force=True)
    res = client.get("/api/visits/due")
    assert res.status_code == 200
    due = res.json()
    assert len(due) >= 2
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    for d in due:
        assert d["next_visit_date"] <= today_str

def test_csv_export_endpoint():
    """Verify GET /api/export.csv returns text/csv with complete schema columns."""
    seed_database(force=True)
    res = client.get("/api/export.csv")
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    assert "attachment; filename=asha_bol_visits.csv" in res.headers["content-disposition"]
    
    csv_text = res.text
    # Verify header columns
    assert "Beneficiary Name" in csv_text
    assert "BP Systolic" in csv_text
    assert "Danger Flags" in csv_text
    assert "Consent Given" in csv_text
    assert "Raw Transcript" in csv_text

    # Verify rows
    assert "Sunita Verma (Synthetic)" in csv_text
    assert "Radha Devi (Synthetic)" in csv_text
    assert "Hypertensive Crisis / Pre-eclampsia Risk" in csv_text

def test_csv_export_requires_auth_when_not_demo():
    """Verify CSV export is protected when DEMO_MODE=false."""
    settings.demo_mode = False
    settings.admin_token = "admin-secret-token"

    # Unauthorized -> 403
    unauth_res = client.get("/api/export.csv")
    assert unauth_res.status_code == 403

    # Authorized -> 200
    auth_res = client.get("/api/export.csv", headers={"X-Admin-Token": "admin-secret-token"})
    assert auth_res.status_code == 200

    settings.demo_mode = True

def test_main_flow_remains_functional_after_seeding():
    """Verify that recording a new visit works seamlessly when database is already seeded."""
    seed_database(force=True)
    
    # 1. Extract a new visit
    extract_payload = {
        "transcript": "Sunita, 8 months pregnant, BP 118 by 76, iron tablets given, next visit in two weeks",
        "language": "en-IN"
    }
    ext_res = client.post("/api/extract", json=extract_payload)
    assert ext_res.status_code == 200
    extracted = ext_res.json()["extracted"]

    # 2. Confirm and save
    save_payload = {
        **extracted,
        "consent_given": True,
        "confirmed": True
    }
    save_res = client.post("/api/visits", json=save_payload)
    assert save_res.status_code == 201

    # Total visits should now be 7 + 1 = 8
    all_visits = client.get("/api/visits").json()
    assert len(all_visits) == 8
