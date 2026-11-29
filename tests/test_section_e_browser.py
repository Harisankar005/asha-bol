"""Comprehensive Section E browser QA tests using Playwright + real Uvicorn server."""
import csv
import io
import os
import re
import socket
import subprocess
import sys
import time

import pytest
from playwright.sync_api import sync_playwright

from app.config import settings
from app.database import init_db, save_visit_record

BASE_DIR = os.path.dirname(os.path.dirname(__file__))


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _launch_browser(p):
    for ch in ("msedge", "chrome", None):
        try:
            return p.chromium.launch(channel=ch) if ch else p.chromium.launch()
        except Exception:
            continue
    return None


@pytest.fixture(scope="module")
def live_server(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("pw_db") / "pw_qa.db"
    port = _find_free_port()
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env["DEMO_MODE"] = "true"
    env["APP_TIMEZONE"] = "Asia/Kolkata"
    env["GEMINI_API_KEY"] = ""

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    import urllib.request

    ready = False
    for _ in range(40):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as r:
                if r.status == 200:
                    ready = True
                    break
        except Exception:
            time.sleep(0.25)

    if not ready:
        proc.terminate()
        pytest.fail("Live test server failed to start")

    yield {"url": f"http://127.0.0.1:{port}", "db_file": db_file}

    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def test_section_e_browser_end_to_end(live_server):
    """Covers E1-E12 against live FastAPI server in headless browser."""
    base_url = live_server["url"]
    db_file = live_server["db_file"]

    with sync_playwright() as p:
        browser = _launch_browser(p)
        if browser is None:
            pytest.skip("No Chromium/Edge browser binary available for Playwright")

        try:
            # ------------------------------------------------------------------
            # 1. E12 Console clean, E8 Responsive (320/375/768/1280), E9 A11y, E10 Dates
            # ------------------------------------------------------------------
            context = browser.new_context(viewport={"width": 1280, "height": 900})
            page = context.new_page()
            console_errors = []
            page_errors = []
            page.on("console", lambda msg: console_errors.append(msg.text) if msg.type in ("error", "warning") else None)
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            page.goto(base_url, wait_until="networkidle")

            # E9: Every visible form input/select/textarea has a label[for]
            unlabelled = page.evaluate("""() => {
              const fields = Array.from(document.querySelectorAll('input, select, textarea'));
              return fields.filter(el => {
                if (!el.id) return true;
                return !document.querySelector(`label[for="${el.id}"]`) && !el.closest('label');
              }).map(el => el.id || el.tagName);
            }""")
            assert unlabelled == [], f"Unlabelled inputs: {unlabelled}"

            # E9: aria-live regions present
            assert page.get_attribute("#toast-message", "aria-live") == "polite"
            assert page.get_attribute("#danger-banner", "aria-live") == "assertive"

            # E8: Check viewports 320, 375, 768, 1280 across all 4 tabs
            for width in (320, 375, 768, 1280):
                page.set_viewport_size({"width": width, "height": 850})
                for tab_selector in (
                    '[data-tab="record-tab"]',
                    '[data-tab="visits-tab"]',
                    '[data-tab="flagged-tab"]',
                    '[data-tab="export-tab"]',
                ):
                    page.click(tab_selector)
                    overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
                    assert not overflow, f"Horizontal overflow at width={width} on {tab_selector}"
                    banner_box = page.locator(".synthetic-notice-banner").bounding_box()
                    assert banner_box and banner_box["height"] > 0

                # Tap target >= 44px on nav tabs
                tab_box = page.locator('[data-tab="record-tab"]').bounding_box()
                assert tab_box["height"] >= 44

            # E10: DD/MM/YYYY on Visits tab and CSV
            page.set_viewport_size({"width": 1280, "height": 900})
            page.click('[data-tab="visits-tab"]')
            page.wait_for_selector("#visits-tbody tr.visit-row")
            date_cell = page.locator("#visits-tbody tr.visit-row td").nth(2).inner_text().strip()
            assert re.match(r"^\d{2}/\d{2}/\d{4}$", date_cell), f"Expected DD/MM/YYYY, got {date_cell}"

            csv_res = context.request.get(f"{base_url}/api/export.csv")
            assert csv_res.status == 200
            csv_rows = list(csv.reader(io.StringIO(csv_res.text())))
            assert "Asia/Kolkata" in csv_rows[0][1]
            assert re.match(r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}$", csv_rows[1][1])

            # E12: Zero console errors/warnings during normal traversal
            assert console_errors == [], f"Console errors/warnings detected: {console_errors}"
            assert page_errors == [], f"Page errors detected: {page_errors}"
            context.close()

            # ------------------------------------------------------------------
            # 2. E4 Unsupported browser + E5 Offline + E6 Reload + E7 pageshow
            # ------------------------------------------------------------------
            ctx_unsup = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx_unsup.add_init_script("""
              delete window.SpeechRecognition;
              delete window.webkitSpeechRecognition;
            """)
            p_unsup = ctx_unsup.new_page()
            p_unsup.goto(base_url, wait_until="networkidle")
            assert p_unsup.is_visible("#browser-warning")

            # Consent flow + E6 reload check
            p_unsup.check("#consent-checkbox")
            p_unsup.click("#accept-consent-btn")
            p_unsup.fill("#transcript-input", "Sunita, 8 months pregnant, BP 118 by 76, iron tablets given")
            p_unsup.click("#parse-btn")
            p_unsup.wait_for_selector("#review-card:not(.hidden)")

            # E6: Reload during review resets consent and saves nothing
            p_unsup.reload(wait_until="networkidle")
            assert not p_unsup.is_checked("#consent-checkbox")
            assert p_unsup.is_disabled("#accept-consent-btn")

            # E7: pageshow resets consent
            p_unsup.check("#consent-checkbox")
            p_unsup.evaluate("window.dispatchEvent(new Event('pageshow'))")
            assert not p_unsup.is_checked("#consent-checkbox")

            # E5: Offline mid-session (server unreachable) + recovery
            p_unsup.check("#consent-checkbox")
            p_unsup.click("#accept-consent-btn")
            p_unsup.fill("#transcript-input", "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai")
            ctx_unsup.set_offline(True)
            p_unsup.evaluate("window.dispatchEvent(new Event('offline'))")
            assert p_unsup.is_visible("#offline-alert")
            assert "extraction, review and saving work offline" in p_unsup.inner_text("#offline-alert").lower()
            p_unsup.click("#parse-btn")
            p_unsup.wait_for_selector("#action-error-alert:not(.hidden)")
            assert "cannot reach the server" in p_unsup.inner_text("#action-error-alert").lower()
            assert "Radha ka BP 150 by 100" in p_unsup.input_value("#transcript-input")

            # Recover online
            ctx_unsup.set_offline(False)
            p_unsup.evaluate("window.dispatchEvent(new Event('online'))")
            p_unsup.wait_for_selector("#offline-alert:has-text('Back online')")
            p_unsup.wait_for_selector("#offline-alert", state="hidden", timeout=6000)
            p_unsup.click("#parse-btn")
            p_unsup.wait_for_selector("#review-card:not(.hidden)")
            assert p_unsup.is_visible("#danger-banner")
            p_unsup.click("#confirm-save-btn")
            p_unsup.wait_for_selector("#visits-tab.active")
            ctx_unsup.close()

            # ------------------------------------------------------------------
            # 3. E2 Speech errors + E3 Rapid start/stop clicks
            # ------------------------------------------------------------------
            ctx_speech = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx_speech.add_init_script("""
              window.SpeechRecognition = class MockSpeech {
                constructor() { window.__lastSpeech = this; }
                start() { setTimeout(() => { if (this.onstart) this.onstart(); }, 10); }
                stop() { if (this.onend) this.onend(); }
              };
            """)
            p_sp = ctx_speech.new_page()
            p_sp.goto(base_url, wait_until="networkidle")
            p_sp.check("#consent-checkbox")
            p_sp.click("#accept-consent-btn")

            # E3: Rapid 6 clicks on mic button never gets stuck in Listening
            for _ in range(6):
                p_sp.click("#mic-btn")
            p_sp.wait_for_timeout(80)
            assert "Listening" not in p_sp.inner_text("#mic-status-label")

            # E2: All 5 speech error states
            for err_code in ("not-allowed", "no-speech", "aborted", "network", "language-not-supported"):
                p_sp.evaluate(f"window.__lastSpeech.onerror({{ error: '{err_code}' }})")
                assert "recording" not in (p_sp.get_attribute("#mic-btn", "class") or "")
                assert p_sp.is_enabled("#transcript-input")
                if err_code == "not-allowed":
                    assert p_sp.is_visible("#permission-alert")
                else:
                    assert p_sp.is_visible("#speech-error-alert")
            ctx_speech.close()

            # ------------------------------------------------------------------
            # 4. E1 XSS verification + E11 500-visit pagination performance
            # ------------------------------------------------------------------
            ctx_xss = browser.new_context(viewport={"width": 1280, "height": 900})
            p_xss = ctx_xss.new_page()

            xss_payload = {
                "beneficiary_name": "<img src=x onerror=\"window.__xss=1\">",
                "beneficiary_type": "pregnant woman",
                "visit_type": "<script>window.__xss=2</script>",
                "bp_systolic": 155,
                "bp_diastolic": 100,
                "symptoms": ["<img src=x onerror=\"window.__xss=3\">"],
                "actions_taken": ["<script>window.__xss=4</script>"],
                "danger_flags": ["Blood Pressure At or Above 140/90 Threshold"],
                "danger_reasons": ["Blood pressure above threshold."],
                "raw_transcript": "<svg onload=\"window.__xss=5\">",
                "consent_given": True,
                "confirmed": True,
            }
            save_xss = ctx_xss.request.post(f"{base_url}/api/visits", data=xss_payload)
            assert save_xss.status == 201

            p_xss.goto(base_url, wait_until="networkidle")
            p_xss.click('[data-tab="visits-tab"]')
            p_xss.wait_for_selector("#visits-tbody tr.visit-row")
            p_xss.locator("#visits-tbody tr.visit-row").first.click()
            p_xss.click('[data-tab="flagged-tab"]')
            assert p_xss.evaluate("window.__xss === undefined")

            # E11: Insert 500 synthetic visits directly into the live DB and verify fast paginated render
            orig_url = settings.database_url
            settings.database_url = f"sqlite:///{db_file.as_posix()}"
            try:
                init_db()
                for i in range(500):
                    save_visit_record(
                        {
                            "beneficiary_name": f"Perf Patient {i}",
                            "beneficiary_type": "pregnant woman",
                            "bp_systolic": 118,
                            "bp_diastolic": 76,
                            "raw_transcript": f"Perf visit {i}",
                            "consent_given": True,
                            "confirmed": True,
                            "created_at": "2026-11-28T01:00:00+00:00",
                        }
                    )
            finally:
                settings.database_url = orig_url

            t0 = time.monotonic()
            p_xss.click('[data-tab="visits-tab"]')
            p_xss.click("#refresh-visits-btn")
            p_xss.wait_for_selector("#visits-pagination:not(.hidden)")
            render_elapsed = time.monotonic() - t0
            assert render_elapsed < 3.0
            assert p_xss.locator("#visits-tbody tr.visit-row").count() == 50
            assert "Page 1/" in p_xss.inner_text("#page-info-label")
            p_xss.click("#next-page-btn")
            assert "Showing 51" in p_xss.inner_text("#page-info-label")
            ctx_xss.close()
        finally:
            browser.close()
