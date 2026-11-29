"""Playwright E2E tests for offline UX, on-device speech states, and server-unreachable handling."""
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

import pytest
from playwright.sync_api import sync_playwright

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
def live_server_offline(tmp_path_factory):
    db_file = tmp_path_factory.mktemp("pw_offline_db") / "offline_qa.db"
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

    ready = False
    for _ in range(40):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as resp:
                if resp.status == 200:
                    ready = True
                    break
        except Exception:
            time.sleep(0.25)

    assert ready, "Uvicorn test server failed to start for offline suite"
    yield f"http://127.0.0.1:{port}"
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


def _forward_localhost_api(route):
    req = urllib.request.Request(
        route.request.url,
        data=route.request.post_data.encode("utf-8") if route.request.post_data else None,
        method=route.request.method,
        headers={k: v for k, v in route.request.headers.items() if k.lower() != "content-length"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            route.fulfill(status=resp.status, headers=dict(resp.headers), body=resp.read())
    except urllib.error.HTTPError as err:
        route.fulfill(status=err.code, headers=dict(err.headers), body=err.read())


def test_offline_detection_mic_guard_and_speech_network_error(live_server_offline):
    """Verify A1-A5: offline calm notice, focus to transcript, mic disable/restore, real network error."""
    with sync_playwright() as p:
        browser = _launch_browser(p)
        if not browser:
            pytest.skip("No Chromium binary available")
        try:
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx.add_init_script("""
              window.__mockStarts = 0;
              window.SpeechRecognition = class MockCloudSpeech {
                constructor() { window.__lastCloudSpeech = this; }
                start() { window.__mockStarts += 1; if (this.onstart) this.onstart(); }
                stop() { if (this.onend) this.onend(); }
              };
            """)
            page = ctx.new_page()
            console_errors = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

            page.goto(live_server_offline, wait_until="networkidle")
            page.check("#consent-checkbox")
            page.click("#accept-consent-btn")
            page.fill("#transcript-input", "Partial visit note stays untouched")

            # Go offline
            ctx.set_offline(True)
            page.evaluate("window.dispatchEvent(new Event('offline'))")

            assert page.is_visible("#offline-alert")
            offline_classes = page.get_attribute("#offline-alert", "class") or ""
            assert "alert-info" in offline_classes
            assert page.get_attribute("#offline-alert", "role") == "status"
            assert (
                page.inner_text("#offline-alert-text")
                == "You're offline. Voice needs internet. You can still type the visit note below. Extraction, review and saving work offline."
            )
            assert page.is_disabled("#mic-btn")
            assert page.get_attribute("#mic-btn", "aria-label")
            assert page.get_attribute("#mic-btn", "title")
            assert page.evaluate("document.activeElement.id === 'transcript-input'")
            assert page.input_value("#transcript-input") == "Partial visit note stays untouched"
            assert page.evaluate("window.__mockStarts") == 0

            # Recover online
            ctx.set_offline(False)
            page.evaluate("window.dispatchEvent(new Event('online'))")
            assert page.is_enabled("#mic-btn")
            assert page.is_visible("#offline-alert")
            assert page.inner_text("#offline-alert-text") == "Back online. Voice is available again."
            page.wait_for_selector("#offline-alert", state="hidden", timeout=6000)

            # Real speech 'network' error while navigator.onLine is true (A3)
            page.click("#mic-btn")
            page.wait_for_timeout(30)
            assert page.evaluate("window.__mockStarts") == 1
            page.evaluate("window.__lastCloudSpeech.onerror({ error: 'network' })")
            assert page.is_visible("#speech-error-alert")
            assert (
                page.inner_text("#speech-error-alert")
                == "The speech service could not be reached. Try again, or type your note below."
            )
            assert page.is_hidden("#offline-alert")
            assert page.input_value("#transcript-input") == "Partial visit note stays untouched"
            assert console_errors == []
            ctx.close()
        finally:
            browser.close()


def test_on_device_speech_progressive_enhancement_states(live_server_offline):
    """Verify B1-B4: API missing, unavailable, available, install+cancel, and install failure."""
    with sync_playwright() as p:
        browser = _launch_browser(p)
        if not browser:
            pytest.skip("No Chromium binary available")
        try:
            # 1. API missing (no SpeechRecognition.available / install)
            ctx_missing = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx_missing.add_init_script("""
              window.SpeechRecognition = class PlainSpeech {
                start() { if (this.onstart) this.onstart(); }
                stop() { if (this.onend) this.onend(); }
              };
            """)
            p_missing = ctx_missing.new_page()
            errs_missing = []
            p_missing.on("console", lambda m: errs_missing.append(m.text) if m.type == "error" else None)
            p_missing.goto(live_server_offline, wait_until="networkidle")
            p_missing.check("#consent-checkbox")
            p_missing.click("#accept-consent-btn")
            assert p_missing.is_hidden("#offline-voice-box")
            assert errs_missing == []
            ctx_missing.close()

            # 2-5: Mocked Web Speech on-device API covering all language states
            ctx_od = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx_od.add_init_script("""
              window.__odLangState = {
                'hi-IN': 'downloadable',
                'ml-IN': 'unavailable',
                'ta-IN': 'downloadable',
                'en-IN': 'available',
              };
              window.__failInstallFor = { 'ta-IN': true };
              window.__odInstances = [];

              window.SpeechRecognition = class MockOnDeviceSpeech {
                static async available(opts) {
                  const lang = (opts && opts.langs && opts.langs[0]) || 'en-IN';
                  return window.__odLangState[lang] || 'unavailable';
                }
                static async install(opts) {
                  const lang = (opts && opts.langs && opts.langs[0]) || 'en-IN';
                  if (lang === 'hi-IN') {
                    return new Promise((resolve) => {
                      window.__resolveHiInstall = (ok) => {
                        if (ok) window.__odLangState['hi-IN'] = 'available';
                        resolve(ok);
                      };
                    });
                  }
                  if (window.__failInstallFor[lang]) {
                    throw new Error('network_install_error');
                  }
                  window.__odLangState[lang] = 'available';
                  return true;
                }
                constructor() {
                  this.processLocally = false;
                  window.__odInstances.push(this);
                }
                start() { if (this.onstart) this.onstart(); }
                stop() { if (this.onend) this.onend(); }
              };
            """)
            page = ctx_od.new_page()
            errs_od = []
            page.on("console", lambda m: errs_od.append(m.text) if m.type == "error" else None)
            page.goto(live_server_offline, wait_until="networkidle")
            page.check("#consent-checkbox")
            page.click("#accept-consent-btn")

            # (4a) Install needed -> Cancel download resets toggle cleanly
            assert page.is_visible("#offline-voice-box")
            assert not page.is_checked("#offline-voice-toggle")
            assert "needs download" in page.inner_text("#offline-voice-status").lower()
            page.check("#offline-voice-toggle")
            page.wait_for_selector("#cancel-pack-install-btn:not(.hidden)")
            assert "downloading" in page.inner_text("#offline-voice-status").lower()
            page.click("#cancel-pack-install-btn")
            page.evaluate("window.__resolveHiInstall && window.__resolveHiInstall(true)")
            assert not page.is_checked("#offline-voice-toggle")
            assert "cancelled" in page.inner_text("#offline-voice-status").lower()

            # Reset hi-IN to downloadable and complete install cleanly
            page.evaluate("window.__odLangState['hi-IN'] = 'downloadable'")
            page.check("#offline-voice-toggle")
            page.wait_for_selector("#cancel-pack-install-btn:not(.hidden)")
            page.evaluate("window.__resolveHiInstall(true)")
            page.wait_for_timeout(50)
            assert page.is_checked("#offline-voice-toggle")
            assert "enabled" in page.inner_text("#offline-voice-status").lower()

            # (2) Language unavailable (ml-IN)
            page.select_option("#language-select", "ml-IN")
            page.wait_for_timeout(50)
            assert not page.is_checked("#offline-voice-toggle")
            assert page.is_disabled("#offline-voice-toggle")
            assert "unavailable" in page.inner_text("#offline-voice-status").lower()

            # (5) Install failed (ta-IN)
            page.select_option("#language-select", "ta-IN")
            page.wait_for_timeout(50)
            assert page.is_enabled("#offline-voice-toggle")
            page.click("#offline-voice-toggle")
            page.wait_for_timeout(50)
            assert not page.is_checked("#offline-voice-toggle")
            assert "failed" in page.inner_text("#offline-voice-status").lower()
            assert page.is_enabled("#transcript-input")

            # (3) Language available (en-IN) works even while offline when toggle is ON
            page.select_option("#language-select", "en-IN")
            page.wait_for_timeout(50)
            assert not page.is_checked("#offline-voice-toggle")
            assert "available" in page.inner_text("#offline-voice-status").lower()
            page.check("#offline-voice-toggle")
            ctx_od.set_offline(True)
            page.evaluate("window.dispatchEvent(new Event('offline'))")
            assert page.is_enabled("#mic-btn")
            page.click("#mic-btn")
            assert page.evaluate("window.__odInstances[window.__odInstances.length - 1].processLocally === true")

            assert errs_od == []
            ctx_od.close()
        finally:
            browser.close()


def test_offline_typed_e2e_and_server_unreachable_message(live_server_offline):
    """Verify C1 (offline + reachable localhost typed E2E) and C2 (server unreachable error)."""
    with sync_playwright() as p:
        browser = _launch_browser(p)
        if not browser:
            pytest.skip("No Chromium binary available")
        try:
            ctx = browser.new_context(viewport={"width": 1280, "height": 900})
            ctx.route(f"{live_server_offline}/api/**", _forward_localhost_api)
            page = ctx.new_page()
            console_errors = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

            page.goto(live_server_offline, wait_until="networkidle")

            # Simulate browser offline while localhost server remains reachable (C1)
            ctx.set_offline(True)
            page.evaluate("window.dispatchEvent(new Event('offline'))")
            assert page.is_visible("#offline-alert")

            page.check("#consent-checkbox")
            page.click("#accept-consent-btn")
            assert page.is_disabled("#mic-btn")

            page.select_option("#language-select", "en-IN")
            page.fill("#transcript-input", "Radha, BP 150 by 100, severe headache and blurred vision")
            page.click("#parse-btn")
            page.wait_for_selector("#review-card:not(.hidden)")
            assert "Severe headache" in page.input_value("#field-symptoms")
            assert "Blurred vision" in page.input_value("#field-symptoms")
            assert page.is_visible("#danger-banner")

            page.click("#confirm-save-btn")
            page.wait_for_selector("#visits-tab.active")
            page.wait_for_selector("#visits-tbody tr:has-text('Radha')")
            assert console_errors == []

            # Simulate server unreachable on extract (C2) while keeping user's note
            page.click(".nav-tab[data-tab='record-tab']")
            draft = "Kamla, 6 months pregnant, BP 120 by 78, calcium tablets provided"
            page.fill("#transcript-input", draft)

            ctx.unroute(f"{live_server_offline}/api/**")
            ctx.route(f"{live_server_offline}/api/extract", lambda route: route.abort("failed"))
            page.click("#parse-btn")
            page.wait_for_selector("#action-error-alert:not(.hidden)")
            assert (
                page.inner_text("#action-error-alert")
                == "Cannot reach the server. Your note is still in the box. Try again when you're connected."
            )
            assert page.input_value("#transcript-input") == draft
            ctx.close()
        finally:
            browser.close()
