"""Tests for PWA manifest, offline service worker, and >=44px mobile touch targets."""

import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright

from app.main import app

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


def test_manifest_and_icons_served():
    """manifest.json and all declared PWA icons resolve cleanly with expected metadata."""
    with TestClient(app) as client:
        res = client.get("/manifest.json")
        assert res.status_code == 200
        assert "manifest" in res.headers.get("content-type", "")
        manifest = res.json()
        assert manifest["short_name"] == "ASHA Bol"
        assert manifest["display"] == "standalone"
        assert manifest["start_url"] == "/"
        assert manifest["scope"] == "/"
        assert len(manifest["icons"]) >= 2

        for icon in manifest["icons"]:
            icon_res = client.get(icon["src"])
            assert icon_res.status_code == 200, f"Icon missing: {icon['src']}"
            assert len(icon_res.content) > 0


def test_service_worker_served_and_csp_allows_pwa():
    """sw.js is served at root scope, uses versioned network-first cache, and CSP allows self workers & manifests."""
    with TestClient(app) as client:
        sw_res = client.get("/sw.js")
        assert sw_res.status_code == 200
        assert "javascript" in sw_res.headers.get("content-type", "")
        assert "no-cache" in sw_res.headers.get("cache-control", "")
        assert "asha-bol-shell-v" in sw_res.text
        assert "/api/" in sw_res.text
        assert "/health" in sw_res.text

        root_res = client.get("/")
        csp = root_res.headers.get("content-security-policy", "")
        assert "worker-src 'self'" in csp
        assert "manifest-src 'self'" in csp
        assert "unsafe-inline" not in csp


def test_api_never_cached_or_answered_from_service_worker_cache(tmp_path):
    """Real browser verification that /api/* and /health never enter Cache Storage and always hit network."""
    db_file = tmp_path / "sw_nocache.db"
    port = _find_free_port()
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env["DEMO_MODE"] = "true"
    env["APP_TIMEZONE"] = "Asia/Kolkata"

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.25)

        url = f"http://127.0.0.1:{port}"
        with sync_playwright() as p:
            browser = _launch_browser(p)
            if browser is None:
                pytest.skip("No Chromium/Edge browser binary available for Playwright")

            ctx = browser.new_context(viewport={"width": 1280, "height": 800})
            ctx.add_init_script("""
              window.__cspViolations = [];
              document.addEventListener('securitypolicyviolation', (e) => window.__cspViolations.push(e.violatedDirective));
            """)
            page = ctx.new_page()
            console_errs = []
            page.on("console", lambda m: console_errs.append(m.text) if m.type == "error" else None)

            page.goto(url, wait_until="networkidle")
            sw_state = page.evaluate("""async () => {
              const reg = await navigator.serviceWorker.ready;
              return { scope: new URL(reg.scope).pathname, active: Boolean(reg.active) };
            }""")
            assert sw_state == {"scope": "/", "active": True}

            # Reload once so SW is actively controlling all page fetches, then exercise /api/* and /health
            page.reload(wait_until="networkidle")
            controlled = page.evaluate("Boolean(navigator.serviceWorker.controller)")
            assert controlled is True

            first_visits = page.evaluate("fetch('/api/visits').then(r => r.json())")
            # Insert a brand-new visit and confirm /api/visits reflects it immediately (never cached)
            save_status = page.evaluate("""async () => {
              const r = await fetch('/api/visits', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                  beneficiary_name: 'SW Live Network Check',
                  beneficiary_type: 'pregnant woman',
                  raw_transcript: 'Routine visit',
                  consent_given: true,
                  confirmed: true
                })
              });
              return r.status;
            }""")
            assert save_status == 201
            second_visits = page.evaluate("fetch('/api/visits').then(r => r.json())")
            assert len(second_visits) == len(first_visits) + 1
            assert any(v["beneficiary_name"] == "SW Live Network Check" for v in second_visits)

            # Inspect Cache Storage directly: zero /api/ or /health URLs permitted
            cached_urls = page.evaluate("""async () => {
              const names = await caches.keys();
              const urls = [];
              for (const n of names) {
                const c = await caches.open(n);
                const reqs = await c.keys();
                for (const r of reqs) urls.push({ cache: n, path: new URL(r.url).pathname });
              }
              return urls;
            }""")
            assert len(cached_urls) >= 1
            assert all(item["cache"] == "asha-bol-shell-v2" for item in cached_urls)
            assert not any(
                item["path"].startswith("/api/") or item["path"] in ("/health", "/sw.js")
                for item in cached_urls
            ), f"Forbidden cached API/SW path: {cached_urls}"

            assert console_errs == []
            assert page.evaluate("window.__cspViolations") == []

            # Offline check: /api/visits and /health MUST fail network fetch rather than serving cache
            ctx.set_offline(True)
            api_failed = page.evaluate("fetch('/api/visits').then(() => false).catch(() => true)")
            health_failed = page.evaluate("fetch('/health').then(() => false).catch(() => true)")
            assert api_failed is True
            assert health_failed is True

            # Meanwhile HTML, JS, CSS still load from offline cache cleanly
            page.reload(wait_until="domcontentloaded")
            assert "ASHA Bol" in page.title()
            assert page.is_visible("#consent-screen")

            ctx.close()
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_pwa_offline_shell_and_44px_mobile_touch_targets(tmp_path):
    """Browser registers SW, serves '/' while offline, and enforces >=44px touch targets on 375px mobile."""
    db_file = tmp_path / "pwa_test.db"
    port = _find_free_port()
    env = os.environ.copy()
    env["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    env["DEMO_MODE"] = "true"
    env["APP_TIMEZONE"] = "Asia/Kolkata"

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(40):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as r:
                    if r.status == 200:
                        break
            except Exception:
                time.sleep(0.25)

        url = f"http://127.0.0.1:{port}"
        with sync_playwright() as p:
            browser = _launch_browser(p)
            if browser is None:
                pytest.skip("No Chromium/Edge browser binary available for Playwright")

            ctx = browser.new_context(viewport={"width": 375, "height": 812}, is_mobile=True, has_touch=True)
            ctx.add_init_script("window.SpeechRecognition = class MockSpeech { start() {} stop() {} };")
            page = ctx.new_page()
            console_errors = []
            page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)

            page.goto(url, wait_until="networkidle")

            # Wait for service worker to register and become active
            sw_active = page.evaluate("""async () => {
              const reg = await navigator.serviceWorker.ready;
              return Boolean(reg && reg.active);
            }""")
            assert sw_active is True

            # Verify >=44px tap targets on visible interactive controls across screens
            page.check("#consent-checkbox")
            consent_box = page.locator("label.consent-checkbox-label").bounding_box()
            assert consent_box and consent_box["height"] >= 44
            page.click("#accept-consent-btn")

            small_targets = page.evaluate("""() => {
              const els = Array.from(document.querySelectorAll('button, a.btn, select, input:not([type="checkbox"]), textarea, [role="tab"]'));
              return els.filter(el => {
                const r = el.getBoundingClientRect();
                return r.width > 0 && r.height > 0 && (r.height < 44 || r.width < 44);
              }).map(el => ({ id: el.id || el.className, w: el.getBoundingClientRect().width, h: el.getBoundingClientRect().height }));
            }""")
            assert small_targets == [], f"Touch targets below 44px: {small_targets}"

            # Confirm zero horizontal overflow on 375px mobile
            assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth")

            # Go offline and reload '/' — Service Worker must serve the offline app shell
            ctx.set_offline(True)
            page.reload(wait_until="domcontentloaded")
            assert "ASHA Bol" in page.title()
            assert page.is_visible("#consent-screen")

            assert console_errors == [], f"Console errors: {console_errors}"
            ctx.close()
            browser.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
