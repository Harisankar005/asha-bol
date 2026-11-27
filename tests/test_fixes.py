"""Tests for timezone/midnight IST due logic, idempotent seeding, CSV copy, consent reset, and banner visibility."""
import os
import shutil
import subprocess
from datetime import datetime, timezone
import pytest
from starlette.testclient import TestClient

from app.main import app
from app.config import settings, get_app_today_str
from app.database import init_db, get_connection, get_all_visits, get_due_visits, save_visit_record
from app.seed import seed_database

client = TestClient(app)
BASE_DIR = os.path.dirname(os.path.dirname(__file__))

@pytest.fixture(autouse=True)
def clean_db():
    init_db()
    conn = get_connection()
    conn.execute("DELETE FROM audit_logs;")
    conn.execute("DELETE FROM visits;")
    conn.commit()
    conn.close()
    settings.demo_mode = True
    settings.app_timezone = "Asia/Kolkata"

def test_ist_midnight_fixed_clock_due_and_seed():
    """Verify due/overdue and seed dates follow Asia/Kolkata around midnight IST (23:30 UTC vs 00:30 UTC)."""
    # 2026-11-27 23:30 UTC == 2026-11-28 05:00 IST (already Nov 28 in Kolkata, still Nov 27 in UTC)
    utc_2330 = datetime(2026, 11, 27, 23, 30, tzinfo=timezone.utc)
    # 2026-11-28 00:30 UTC == 2026-11-28 06:00 IST
    utc_0030 = datetime(2026, 11, 28, 0, 30, tzinfo=timezone.utc)
    # 2026-11-27 18:00 UTC == 2026-11-27 23:30 IST (just before IST midnight)
    utc_1800 = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)

    assert get_app_today_str(utc_1800) == "2026-11-27"
    assert get_app_today_str(utc_2330) == "2026-11-28"
    assert get_app_today_str(utc_0030) == "2026-11-28"

    # Seed using fixed clock at 23:30 UTC (2026-11-28 IST)
    seeded = seed_database(only_if_demo_missing=True, reference_utc=utc_2330)
    assert seeded == 7

    visits = get_all_visits()
    meera = next(v for v in visits if "Baby of Meera" in v["beneficiary_name"])
    priya = next(v for v in visits if "Priya Nair" in v["beneficiary_name"])
    radha = next(v for v in visits if "Radha Devi" in v["beneficiary_name"])

    # In IST at 23:30 UTC, today is 2026-11-28, overdue is 2026-11-26, tomorrow is 2026-11-29
    assert meera["next_visit_date"] == "2026-11-28"
    assert priya["next_visit_date"] == "2026-11-26"
    assert radha["next_visit_date"] == "2026-11-29"

    # Before IST midnight (18:00 UTC = 23:30 IST on Nov 27): only Priya (Nov 26) is due/overdue
    due_before_ist_midnight = get_due_visits(reference_utc=utc_1800)
    assert [v["beneficiary_name"] for v in due_before_ist_midnight] == [priya["beneficiary_name"]]

    # At 23:30 UTC (05:00 IST on Nov 28) and 00:30 UTC (06:00 IST on Nov 28): both Priya and Meera are due
    for clock in (utc_2330, utc_0030):
        due_names = {v["beneficiary_name"] for v in get_due_visits(reference_utc=clock)}
        assert meera["beneficiary_name"] in due_names
        assert priya["beneficiary_name"] in due_names
        assert radha["beneficiary_name"] not in due_names

    # Verify APP_TIMEZONE override works
    settings.app_timezone = "UTC"
    assert get_app_today_str(utc_2330) == "2026-11-27"
    settings.app_timezone = "Asia/Kolkata"

def test_seed_button_is_idempotent_and_gated_by_demo_mode():
    """Verify POST /api/seed is idempotent when called repeatedly and blocked when DEMO_MODE=false."""
    # Save a non-synthetic manual visit first
    save_visit_record({
        "beneficiary_name": "Manual Test Patient",
        "beneficiary_type": "other",
        "raw_transcript": "Routine check",
        "consent_given": True,
        "confirmed": True,
    })

    # First click of Load Synthetic Sample Data -> adds 7 demo records (total 8)
    res1 = client.post("/api/seed")
    assert res1.status_code == 200
    assert res1.json()["status"] == "seeded"
    assert res1.json()["records_seeded"] == 7
    assert len(get_all_visits()) == 8

    # Second click -> idempotent, adds 0 records (total stays 8)
    res2 = client.post("/api/seed")
    assert res2.status_code == 200
    assert res2.json()["status"] == "already_seeded"
    assert res2.json()["records_seeded"] == 0
    assert len(get_all_visits()) == 8

    # When DEMO_MODE=false, POST /api/seed is forbidden even with valid ADMIN_TOKEN
    settings.demo_mode = False
    settings.admin_token = "admin-token-123"
    res3 = client.post("/api/seed", headers={"X-Admin-Token": "admin-token-123"})
    assert res3.status_code == 403

def test_csv_card_text_and_no_hmis_mentions():
    """Verify exact CSV card wording and zero HMIS mentions across HTML and Python API."""
    index_path = os.path.join(BASE_DIR, "app", "static", "index.html")
    main_path = os.path.join(BASE_DIR, "app", "main.py")

    html = open(index_path, "r", encoding="utf-8").read()
    main_py = open(main_path, "r", encoding="utf-8").read()

    assert "Download all recorded visits in standard CSV format for offline reporting." in html
    assert "hmis" not in html.lower()
    assert "hmis" not in main_py.lower()

def test_consent_checkbox_unchecked_and_banner_visible():
    """Verify consent checkbox defaults unchecked with autocomplete=off and demo banner is unclipped outside tabs."""
    index_path = os.path.join(BASE_DIR, "app", "static", "index.html")
    css_path = os.path.join(BASE_DIR, "app", "static", "css", "style.css")
    js_path = os.path.join(BASE_DIR, "app", "static", "js", "app.js")

    html = open(index_path, "r", encoding="utf-8").read()
    css = open(css_path, "r", encoding="utf-8").read()
    js = open(js_path, "r", encoding="utf-8").read()

    # Consent checkbox must not have checked attribute and must disable browser autofill persistence
    assert 'id="consent-checkbox" autocomplete="off"' in html
    assert "resetConsentState();" in js
    assert "window.addEventListener('pageshow', resetConsentState);" in js

    # Seed box must default hidden in HTML and only toggle via data.demo_mode
    assert 'id="seed-box" class="export-box hidden"' in html
    assert "if (data.demo_mode)" in js

    # Synthetic banner sits before main-nav/tab-pane and allows wrapping without clipping
    banner_idx = html.index('class="synthetic-notice-banner"')
    nav_idx = html.index('class="main-nav"')
    assert banner_idx < nav_idx
    assert "Demo only:" in html
    assert "synthetic data, do not enter real patient information." in html
    assert "white-space: normal;" in css

def test_frontend_date_formatting_and_consent_reset_real_js():
    """Execute real app/static/js/app.js in Node.js mock DOM to verify consent reset and DD/MM/YYYY formatting."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js is not installed in this environment")

    app_js_path = os.path.join(BASE_DIR, "app", "static", "js", "app.js")
    js_test = f"""
    const fs = require('fs');
    const code = fs.readFileSync({repr(app_js_path)}, 'utf8');

    // Mock minimal DOM to run real app.js initialization
    const elements = {{}};
    function makeEl(id) {{
      return {{
        id,
        value: '',
        textContent: '',
        innerHTML: '',
        checked: id === 'consent-checkbox' ? true : false, // simulate browser restoring checked box
        disabled: false,
        style: {{}},
        className: '',
        classList: {{
          _set: new Set(),
          add(c) {{ this._set.add(c); }},
          remove(c) {{ this._set.delete(c); }},
          contains(c) {{ return this._set.has(c); }},
          toggle(c) {{ this._set.has(c) ? this._set.delete(c) : this._set.add(c); }}
        }},
        addEventListener() {{}},
        setAttribute() {{}},
        getAttribute() {{ return ''; }},
        appendChild() {{}},
        scrollIntoView() {{}},
        focus() {{}},
        querySelector() {{ return null; }}
      }};
    }}

    let domReadyCb = null;
    const windowListeners = {{}};
    global.navigator = {{ onLine: true }};
    global.fetch = () => Promise.resolve({{
      ok: true,
      json: () => Promise.resolve({{
        demo_mode: false,
        app_timezone: 'Asia/Kolkata',
        today_local: '2026-11-28',
        services: {{ gemini_configured: false }}
      }})
    }});
    global.SpeechRecognitionAdapter = {{ isSupported: () => false }};
    global.document = {{
      addEventListener(ev, cb) {{ if (ev === 'DOMContentLoaded') domReadyCb = cb; }},
      getElementById(id) {{ if (!elements[id]) elements[id] = makeEl(id); return elements[id]; }},
      querySelectorAll() {{ return []; }},
      querySelector() {{ return null; }},
      createElement(tag) {{ return makeEl(tag); }}
    }};
    global.window = {{
      addEventListener(ev, cb) {{ windowListeners[ev] = cb; }}
    }};

    eval(code);
    domReadyCb();

    // 1. Verify consent checkbox was forced unchecked on page load
    const cb = elements['consent-checkbox'];
    const btn = elements['accept-consent-btn'];
    if (cb.checked !== false) throw new Error('Expected consent-checkbox.checked to be false on load');
    if (btn.disabled !== true) throw new Error('Expected accept-consent-btn.disabled to be true on load');

    // Simulate browser bfcache pageshow with checked=true
    cb.checked = true;
    btn.disabled = false;
    windowListeners['pageshow']();
    if (cb.checked !== false || btn.disabled !== true) {{
      throw new Error('Expected pageshow handler to uncheck consent checkbox');
    }}

    // 2. Verify formatDateIN extracted from real app.js
    const fnMatch = code.match(/function formatDateIN\\(dateStr\\) \\{{[\\s\\S]*?\\n  \\}}/);
    if (!fnMatch) throw new Error('formatDateIN not found in app.js');
    const serverHealth = {{ app_timezone: 'Asia/Kolkata' }};
    const formatDateIN = eval('(' + fnMatch[0] + ')');

    if (formatDateIN('2026-11-28') !== '28/11/2026') {{
      throw new Error('Expected 28/11/2026, got ' + formatDateIN('2026-11-28'));
    }}
    if (formatDateIN('2026-11-27T23:30:00Z') !== '28/11/2026') {{
      throw new Error('Expected 28/11/2026 for 23:30 UTC in IST, got ' + formatDateIN('2026-11-27T23:30:00Z'));
    }}
    console.log('REAL_APP_JS_TESTS_OK');
    """
    res = subprocess.run([node_bin, "-e", js_test], capture_output=True, text=True)
    assert res.returncode == 0, f"JS test failed: {res.stderr}\n{res.stdout}"
    assert "REAL_APP_JS_TESTS_OK" in res.stdout
