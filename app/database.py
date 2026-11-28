"""SQLite Database access layer for ASHA Bol.

Manages visits storage, idempotency, concurrency safety, and immutable audit logging.
"""
import csv
import io
import json
import logging
import os
import sqlite3
import threading
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import get_app_today_str, get_app_tz, settings

logger = logging.getLogger(__name__)
_DB_WRITE_LOCK = threading.Lock()


def get_db_path() -> str:
    """Extract file path from sqlite URL or fallback to default data directory."""
    db_url = settings.database_url
    path = db_url.replace("sqlite:///", "", 1) if db_url.startswith("sqlite:///") else "./data/asha_bol.db"

    dir_name = os.path.dirname(path)
    if dir_name and not os.path.exists(dir_name):
        os.makedirs(dir_name, exist_ok=True)
    return path


def get_connection() -> sqlite3.Connection:
    """Returns a configured SQLite connection with row_factory, busy timeout, and WAL mode."""
    conn = sqlite3.connect(get_db_path(), timeout=30.0)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA busy_timeout = 10000;")
        conn.execute("PRAGMA journal_mode = WAL;")
    except sqlite3.OperationalError:
        # Read-only or non-WAL volume FS falls back gracefully; write errors surface cleanly later
        pass
    return conn


def _ensure_tables(conn: sqlite3.Connection) -> None:
    """Creates tables and idempotency index if missing."""
    cursor = conn.cursor()
    existing = cursor.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='visits'"
    ).fetchone()
    if existing:
        cols = {row[1] for row in cursor.execute("PRAGMA table_info(visits);").fetchall()}
        if "idempotency_key" in cols:
            return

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
        idempotency_key TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # Backward-compatible migration if existing DB lacks idempotency_key column
    cursor.execute("PRAGMA table_info(visits);")
    cols = {row[1] for row in cursor.fetchall()}
    if "idempotency_key" not in cols:
        cursor.execute("ALTER TABLE visits ADD COLUMN idempotency_key TEXT;")

    cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS idx_visits_idempotency
    ON visits(idempotency_key)
    WHERE idempotency_key IS NOT NULL;
    """)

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


def init_db() -> None:
    """Initializes tables if they do not exist."""
    with _DB_WRITE_LOCK:
        conn = get_connection()
        try:
            _ensure_tables(conn)
            conn.commit()
        finally:
            conn.close()


def check_db_health() -> tuple[bool, str]:
    """Checks database integrity and writability without mutating stored data."""
    try:
        conn = get_connection()
        try:
            _ensure_tables(conn)
            quick = conn.execute("PRAGMA quick_check;").fetchone()
            if not quick or quick[0] != "ok":
                return False, f"integrity_check_failed: {quick[0] if quick else 'unknown'}"
            # Verify write capability on main DB file via rolled-back PRAGMA user_version write
            conn.execute("BEGIN IMMEDIATE;")
            user_ver = int(conn.execute("PRAGMA user_version;").fetchone()[0])
            conn.execute(f"PRAGMA user_version = {user_ver};")
            conn.execute("ROLLBACK;")
            return True, "ok"
        finally:
            conn.close()
    except sqlite3.Error as exc:
        logger.error("Database health check failed: %s", exc)
        return False, str(exc)


def save_visit_record(record: dict[str, Any]) -> tuple[int, bool]:
    """Saves a confirmed visit record and creates an audit log entry.

    Returns:
        (visit_id, is_duplicate): is_duplicate is True if an idempotent duplicate was detected.
    Raises:
        ValueError if consent_given or confirmed is False.
    """
    if not record.get("consent_given"):
        raise ValueError("Consent must be explicitly obtained from the beneficiary before saving.")
    if not record.get("confirmed"):
        raise ValueError("Visit record must be explicitly reviewed and confirmed before saving.")

    with _DB_WRITE_LOCK:
        conn = get_connection()
        try:
            _ensure_tables(conn)
            cursor = conn.cursor()

            idem_key = (record.get("idempotency_key") or "").strip() or None
            if idem_key:
                existing = cursor.execute(
                    "SELECT id FROM visits WHERE idempotency_key = ?",
                    (idem_key,),
                ).fetchone()
                if existing:
                    return int(existing["id"]), True

            # Fallback duplicate check for rapid double-click without idempotency key (within 10s)
            b_name = (record.get("beneficiary_name") or "").strip()
            raw_tr = (record.get("raw_transcript") or "").strip()
            cutoff = (datetime.now(UTC) - timedelta(seconds=10)).isoformat()
            recent_dup = cursor.execute(
                """
                SELECT id FROM visits
                WHERE beneficiary_name = ? AND raw_transcript = ?
                  AND COALESCE(bp_systolic, -1) = COALESCE(?, -1)
                  AND COALESCE(bp_diastolic, -1) = COALESCE(?, -1)
                  AND created_at >= ?
                ORDER BY id DESC LIMIT 1
                """,
                (b_name, raw_tr, record.get("bp_systolic"), record.get("bp_diastolic"), cutoff),
            ).fetchone()
            if recent_dup and not record.get("created_at"):
                return int(recent_dup["id"]), True

            created_at = record.get("created_at") or datetime.now(UTC).isoformat()

            symptoms = record.get("symptoms") or []
            actions_taken = record.get("actions_taken") or []
            danger_flags = record.get("danger_flags") or []
            danger_reasons = record.get("danger_reasons") or []

            cursor.execute(
                """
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
                    idempotency_key,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    b_name,
                    record.get("beneficiary_type", "other"),
                    record.get("visit_type", ""),
                    record.get("pregnancy_months"),
                    record.get("bp_systolic"),
                    record.get("bp_diastolic"),
                    record.get("hemoglobin"),
                    json.dumps(symptoms, ensure_ascii=False),
                    json.dumps(actions_taken, ensure_ascii=False),
                    record.get("next_visit_date"),
                    raw_tr,
                    record.get("language", "hi-IN"),
                    json.dumps(danger_flags, ensure_ascii=False),
                    json.dumps(danger_reasons, ensure_ascii=False),
                    1 if record.get("consent_given") else 0,
                    1 if record.get("confirmed") else 0,
                    idem_key,
                    created_at,
                ),
            )

            visit_id = int(cursor.lastrowid)

            parsed_summary = {
                "beneficiary_type": record.get("beneficiary_type"),
                "bp": f"{record.get('bp_systolic')}/{record.get('bp_diastolic')}"
                if record.get("bp_systolic")
                else None,
                "hemoglobin": record.get("hemoglobin"),
                "danger_flags": danger_flags,
                "actions_taken": actions_taken,
            }

            cursor.execute(
                """
                INSERT INTO audit_logs (
                    visit_id,
                    action,
                    beneficiary_name,
                    raw_transcript,
                    parsed_fields_json,
                    consent_given,
                    timestamp
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    visit_id,
                    "VISIT_RECORD_CONFIRMED_AND_SAVED",
                    b_name,
                    raw_tr,
                    json.dumps(parsed_summary, ensure_ascii=False),
                    1 if record.get("consent_given") else 0,
                    created_at,
                ),
            )

            conn.commit()
            return visit_id, False
        finally:
            conn.close()


def get_all_visits() -> list[dict[str, Any]]:
    """Returns all visits ordered by id descending."""
    conn = get_connection()
    try:
        _ensure_tables(conn)
        rows = conn.execute("SELECT * FROM visits ORDER BY id DESC").fetchall()
        results = []
        for r in rows:
            item = dict(r)
            item["symptoms"] = json.loads(item.get("symptoms_json") or "[]")
            item["actions_taken"] = json.loads(item.get("actions_taken_json") or "[]")
            item["danger_flags"] = json.loads(item.get("danger_flags_json") or "[]")
            item["danger_reasons"] = json.loads(item.get("danger_reasons_json") or "[]")
            item["has_danger_signs"] = len(item["danger_flags"]) > 0
            results.append(item)
        return results
    finally:
        conn.close()


def get_flagged_visits() -> list[dict[str, Any]]:
    """Returns only visits with active danger flags."""
    return [v for v in get_all_visits() if v["has_danger_signs"]]


def get_due_visits(reference_utc: datetime | None = None) -> list[dict[str, Any]]:
    """Returns visits whose next_visit_date is today or earlier in APP_TIMEZONE (default Asia/Kolkata)."""
    today_str = get_app_today_str(reference_utc)
    return [v for v in get_all_visits() if v.get("next_visit_date") and v["next_visit_date"] <= today_str]


def get_all_audit_logs() -> list[dict[str, Any]]:
    """Returns all audit logs ordered by id DESC."""
    conn = get_connection()
    try:
        _ensure_tables(conn)
        rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def sanitize_csv_cell(val: Any) -> str:
    """Neutralizes CSV formula injection (DDE/formula injection).

    Any cell starting with =, +, -, @, tab, newline, or carriage return gets a leading single quote.
    """
    if val is None:
        return ""
    s = str(val)
    if not s:
        return ""
    stripped = s.lstrip(" ")
    if s[0] in ("=", "+", "-", "@", "\t", "\r", "\n") or (stripped and stripped[0] in ("=", "+", "-", "@")):
        return "'" + s
    return s


def _format_csv_date_in(value: str | None, include_time: bool = False) -> str:
    """Formats ISO date/timestamp strings to DD/MM/YYYY (en-IN) in APP_TIMEZONE."""
    if not value:
        return ""
    s = str(value).strip()
    if len(s) == 10 and s[4] == "-" and s[7] == "-":
        # Pure YYYY-MM-DD
        return f"{s[8:10]}/{s[5:7]}/{s[0:4]}"
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        local_dt = dt.astimezone(get_app_tz())
        return local_dt.strftime("%d/%m/%Y %H:%M" if include_time else "%d/%m/%Y")
    except ValueError:
        return s


def export_visits_to_csv() -> str:
    """Generates standard CSV content of all confirmed visits for reporting."""
    visits = get_all_visits()
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow([
        "ID",
        f"Timestamp ({settings.app_timezone})",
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
        "Raw Transcript",
    ])

    for v in visits:
        row = [
            v.get("id"),
            _format_csv_date_in(v.get("created_at"), include_time=True),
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
            _format_csv_date_in(v.get("next_visit_date"), include_time=False),
            v.get("language", ""),
            "YES" if v.get("consent_given") else "NO",
            "YES" if v.get("confirmed") else "NO",
            v.get("raw_transcript", "").replace("\n", " "),
        ]
        writer.writerow([sanitize_csv_cell(cell) for cell in row])

    return output.getvalue()
