"""Unit and integration tests for Phase 4: Visits list, due follow-ups, CSV export, formula neutralization, and seeder."""
import pytest
from starlette.testclient import TestClient
from datetime import datetime, timezone, timedelta
from app.main import app
from app.database import init_db, get_connection, get_all_visits, save_visit_record, sanitize_csv_cell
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

def test_seed_database_dynamic_dates():
    """Verify seed script dynamically computes dates relative to today, producing at least 1 due today and 1 overdue visit."""
    count = seed_database(force=True)
    assert count == 7

    visits = get_all_visits()
    assert len(visits) == 7

    # Check danger cases (should be 3)
    flagged = [v for v in visits if v["has_danger_signs"]]
    assert len(flagged) == 3

    # Check due today and overdue visits
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    due_today = [v for v in visits if v.get("next_visit_date") == today_str]
    overdue = [v for v in visits if v.get("next_visit_date") and v["next_visit_date"] < today_str]
    
    assert len(due_today) >= 1, "Seed must produce at least one visit due today"
    assert len(overdue) >= 1, "Seed must produce at least one overdue visit"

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
    """Verify GET /api/export.csv returns text/csv with complete schema columns and non-diagnostic reasons."""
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

    # Verify rows and observation phrasing
    assert "Sunita Verma (Synthetic)" in csv_text
    assert "Radha Devi (Synthetic)" in csv_text
    assert "Blood Pressure At or Above 140/90 Threshold" in csv_text

def test_csv_formula_injection_neutralization():
    """Verify that any cell starting with =, +, -, @, tab, or CR is neutralized with a leading single quote."""
    # Unit check on sanitizer
    assert sanitize_csv_cell("=SUM(A1:A10)") == "'=SUM(A1:A10)"
    assert sanitize_csv_cell("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert sanitize_csv_cell("-10+20") == "'-10+20"
    assert sanitize_csv_cell("@SUM") == "'@SUM"
    assert sanitize_csv_cell("\tTabPrefix") == "'\tTabPrefix"
    assert sanitize_csv_cell("\rReturnPrefix") == "'\rReturnPrefix"
    assert sanitize_csv_cell("Normal Name") == "Normal Name"
    assert sanitize_csv_cell("") == ""
    assert sanitize_csv_cell(None) == ""

    # Integration check via database record
    malicious_visit = {
        "beneficiary_name": "=cmd|' /C calc'!A0",
        "beneficiary_type": "pregnant woman",
        "visit_type": "+DDE_ATTACK",
        "raw_transcript": "-malicious transcript",
        "symptoms": ["@symptom_injection"],
        "actions_taken": ["\tmalicious_tab"],
        "consent_given": True,
        "confirmed": True
    }
    save_visit_record(malicious_visit)

    res = client.get("/api/export.csv")
    assert res.status_code == 200
    csv_text = res.text
    assert "'=cmd|' /C calc'!A0" in csv_text
    assert "'+DDE_ATTACK" in csv_text
    assert "'-malicious transcript" in csv_text
    assert "'@symptom_injection" in csv_text
    assert "'\tmalicious_tab" in csv_text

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

def test_fresh_volume_and_second_restart_idempotent(tmp_path):
    """Verify startup and auto-seed work on a brand-new empty volume and do not duplicate on restart."""
    original_url = settings.database_url
    original_demo = settings.demo_mode
    fresh_db = tmp_path / "fresh_vol" / "asha_bol.db"
    settings.database_url = f"sqlite:///{fresh_db.as_posix()}"
    settings.demo_mode = True

    try:
        # 1. Brand-new volume: calling seed_database directly without prior init_db()
        first_count = seed_database(force=False)
        assert first_count == 7
        assert fresh_db.exists()

        # 2. Simulate first app lifespan startup & second restart
        with TestClient(app) as c1:
            res1 = c1.get("/api/visits")
            assert res1.status_code == 200
            assert len(res1.json()) == 7

        with TestClient(app) as c2:
            res2 = c2.get("/api/visits")
            assert res2.status_code == 200
            # Must still be 7 (no duplicate seeding on restart)
            assert len(res2.json()) == 7
    finally:
        settings.database_url = original_url
        settings.demo_mode = original_demo
