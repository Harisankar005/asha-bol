"""SQLite Database access layer for ASHA Bol.

Manages visits storage and immutable audit logging.
"""
import sqlite3
import json
import os
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from app.config import settings, get_app_today_str

def get_db_path() -> str:
    """Extract file path from sqlite URL or fallback to default data directory."""
    db_url = settings.database_url
    if db_url.startswith("sqlite:///"):
        path = db_url.replace("sqlite:///", "", 1)
    else:
        path = "./data/asha_bol.db"
    
    # Ensure directory exists
    dir_name = os.path.dirname(path)
    if dir_name and not os.path.exists(dir_name):
        os.makedirs(dir_name, exist_ok=True)
    return path

def get_connection() -> sqlite3.Connection:
    """Returns a configured SQLite connection with row_factory set to sqlite3.Row."""
    conn = sqlite3.connect(get_db_path(), timeout=15.0)
    conn.row_factory = sqlite3.Row
    try:
        # Enable WAL mode for concurrent read/write performance if supported by the volume FS
        conn.execute("PRAGMA journal_mode=WAL;")
    except sqlite3.OperationalError:
        pass
    return conn

def init_db():
    """Initializes tables if they do not exist."""
    conn = get_connection()
    cursor = conn.cursor()

    # Table 1: Visits
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS visits (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        beneficiary_name TEXT,
        beneficiary_type TEXT NOT NULL,
        visit_type TEXT,
        pregnancy_months INTEGER,
        bp_systolic INTEGER,
        bp_diastolic INTEGER,
        hemoglobin REAL,
        symptoms_json TEXT NOT NULL DEFAULT '[]',
        actions_taken_json TEXT NOT NULL DEFAULT '[]',
        next_visit_date TEXT,
        raw_transcript TEXT NOT NULL,
        language TEXT NOT NULL,
        danger_flags_json TEXT NOT NULL DEFAULT '[]',
        danger_reasons_json TEXT NOT NULL DEFAULT '[]',
        consent_given BOOLEAN NOT NULL DEFAULT 0,
        confirmed BOOLEAN NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    );
    """)

    # Table 2: Audit Logs
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        visit_id INTEGER,
        action TEXT NOT NULL,
        beneficiary_name TEXT,
        raw_transcript TEXT NOT NULL,
        parsed_fields_json TEXT NOT NULL,
        consent_given BOOLEAN NOT NULL,
        timestamp TEXT NOT NULL,
        FOREIGN KEY (visit_id) REFERENCES visits(id)
    );
    """)

    conn.commit()
    conn.close()

def save_visit_record(record: Dict[str, Any]) -> int:
    """Saves a confirmed visit record and creates an audit log entry.
    
    Raises ValueError if consent_given or confirmed is False.
    """
    if not record.get("consent_given"):
        raise ValueError("Consent must be explicitly obtained from the beneficiary before saving.")
    if not record.get("confirmed"):
        raise ValueError("Visit record must be explicitly reviewed and confirmed before saving.")

    conn = get_connection()
    cursor = conn.cursor()

    created_at = record.get("created_at") or datetime.now(timezone.utc).isoformat()
    
    symptoms = record.get("symptoms") or []
    actions_taken = record.get("actions_taken") or []
    danger_flags = record.get("danger_flags") or []
    danger_reasons = record.get("danger_reasons") or []

    cursor.execute("""
    INSERT INTO visits (
        beneficiary_name,
        beneficiary_type,
        visit_type,
        pregnancy_months,
        bp_systolic,
        bp_diastolic,
        hemoglobin,
        symptoms_json,
        actions_taken_json,
        next_visit_date,
        raw_transcript,
        language,
        danger_flags_json,
        danger_reasons_json,
        consent_given,
        confirmed,
        created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        record.get("beneficiary_name", "").strip(),
        record.get("beneficiary_type", "other"),
        record.get("visit_type", ""),
        record.get("pregnancy_months"),
        record.get("bp_systolic"),
        record.get("bp_diastolic"),
        record.get("hemoglobin"),
        json.dumps(symptoms, ensure_ascii=False),
        json.dumps(actions_taken, ensure_ascii=False),
        record.get("next_visit_date"),
        record.get("raw_transcript", "").strip(),
        record.get("language", "hi-IN"),
        json.dumps(danger_flags, ensure_ascii=False),
        json.dumps(danger_reasons, ensure_ascii=False),
        1 if record.get("consent_given") else 0,
        1 if record.get("confirmed") else 0,
        created_at
    ))

    visit_id = cursor.lastrowid

    # Create audit log
    parsed_summary = {
        "beneficiary_type": record.get("beneficiary_type"),
        "bp": f"{record.get('bp_systolic')}/{record.get('bp_diastolic')}" if record.get('bp_systolic') else None,
        "hemoglobin": record.get("hemoglobin"),
        "danger_flags": danger_flags,
        "actions_taken": actions_taken
    }

    cursor.execute("""
    INSERT INTO audit_logs (
        visit_id,
        action,
        beneficiary_name,
        raw_transcript,
        parsed_fields_json,
        consent_given,
        timestamp
    ) VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        visit_id,
        "VISIT_RECORD_CONFIRMED_AND_SAVED",
        record.get("beneficiary_name", ""),
        record.get("raw_transcript", ""),
        json.dumps(parsed_summary, ensure_ascii=False),
        1 if record.get("consent_given") else 0,
        created_at
    ))

    conn.commit()
    conn.close()
    return visit_id

def get_all_visits() -> List[Dict[str, Any]]:
    """Returns all visits ordered by created_at descending."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM visits ORDER BY id DESC")
    rows = cursor.fetchall()
    
    results = []
    for r in rows:
        item = dict(r)
        item["symptoms"] = json.loads(item.get("symptoms_json") or "[]")
        item["actions_taken"] = json.loads(item.get("actions_taken_json") or "[]")
        item["danger_flags"] = json.loads(item.get("danger_flags_json") or "[]")
        item["danger_reasons"] = json.loads(item.get("danger_reasons_json") or "[]")
        item["has_danger_signs"] = len(item["danger_flags"]) > 0
        results.append(item)
    conn.close()
    return results

def get_flagged_visits() -> List[Dict[str, Any]]:
    """Returns only visits with active danger flags."""
    all_visits = get_all_visits()
    return [v for v in all_visits if v["has_danger_signs"]]

def get_due_visits(reference_utc: Optional[datetime] = None) -> List[Dict[str, Any]]:
    """Returns visits whose next_visit_date is today or earlier in APP_TIMEZONE (default Asia/Kolkata)."""
    today_str = get_app_today_str(reference_utc)
    all_visits = get_all_visits()
    return [
        v for v in all_visits
        if v.get("next_visit_date") and v["next_visit_date"] <= today_str
    ]

def get_all_audit_logs() -> List[Dict[str, Any]]:
    """Returns all audit logs ordered by id DESC."""
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM audit_logs ORDER BY id DESC")
    rows = cursor.fetchall()
    results = [dict(r) for r in rows]
    conn.close()
    return results

def sanitize_csv_cell(val: Any) -> str:
    """Neutralizes CSV formula injection (DDE/formula injection).
    
    Any cell starting with =, +, -, @, tab or carriage return gets a leading single quote.
    """
    if val is None:
        return ""
    s = str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s

def export_visits_to_csv() -> str:
    """Generates standard CSV content of all confirmed visits for reporting."""
    import csv
    import io

    visits = get_all_visits()
    output = io.StringIO()
    writer = csv.writer(output)

    # Header
    writer.writerow([
        "ID",
        "Timestamp (UTC)",
        "Beneficiary Name",
        "Beneficiary Type",
        "Visit Type",
        "Pregnancy Months",
        "BP Systolic",
        "BP Diastolic",
        "Hemoglobin (g/dL)",
        "Symptoms",
        "Actions Taken",
        "Has Danger Signs",
        "Danger Flags",
        "Danger Reasons",
        "Next Visit Due Date",
        "Language",
        "Consent Given",
        "Confirmed",
        "Raw Transcript"
    ])

    for v in visits:
        row = [
            v.get("id"),
            v.get("created_at"),
            v.get("beneficiary_name", ""),
            v.get("beneficiary_type", ""),
            v.get("visit_type", ""),
            v.get("pregnancy_months") or "",
            v.get("bp_systolic") or "",
            v.get("bp_diastolic") or "",
            v.get("hemoglobin") or "",
            "; ".join(v.get("symptoms", [])),
            "; ".join(v.get("actions_taken", [])),
            "YES" if v.get("has_danger_signs") else "NO",
            "; ".join(v.get("danger_flags", [])),
            "; ".join(v.get("danger_reasons", [])),
            v.get("next_visit_date") or "",
            v.get("language", ""),
            "YES" if v.get("consent_given") else "NO",
            "YES" if v.get("confirmed") else "NO",
            v.get("raw_transcript", "").replace("\n", " ")
        ]
        # Sanitize every cell against formula injection
        writer.writerow([sanitize_csv_cell(cell) for cell in row])

    return output.getvalue()
