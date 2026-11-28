# ASHA Bol — QA, Hardening & Deployment-Readiness Report

## 1. Summary

| Section | Area | PASS | FIXED | OPEN | Total |
| :---: | :--- | :---: | :---: | :---: | :---: |
| **A** | Clean start & deployment failure modes | 6 | 3 | 6 | 15 |
| **B** | API input edge cases | 4 | 10 | 0 | 14 |
| **C** | Danger-rule correctness | 6 | 3 | 0 | 9 |
| **D** | Gemini path & fallback safety | 2 | 5 | 0 | 7 |
| **E** | Frontend & browser behaviour | 4 | 8 | 0 | 12 |
| **F** | Security & privacy | 6 | 1 | 0 | 7 |
| **G** | Documentation honesty | 7 | 1 | 0 | 8 |
| **H** | Judge-facing polish & evaluation | 0 | 5 | 0 | 5 |
| **Total** | **All Sections (A–H)** | **35** | **36** | **6** | **77** |

> **Why 6 items in Section A are OPEN locally:** `docker.exe` (`29.9.3`) and Docker Compose are installed on this Windows host, but the Docker Desktop Linux engine pipe (`//./pipe/dockerDesktopLinuxEngine`) was not running during this session. All code, Dockerfile, `.dockerignore`, and CI fixes were applied and verified statically; live container runtime execution (`A1, A2, A3, A4-runtime, A10-image-size, A12`) remains **OPEN** locally and is executed in Linux CI via `.github/workflows/verify.yml` (`A15`).

---

## 2. Detailed QA Results Table

| ID | What was tested | Result | Commit | Notes |
| :---: | :--- | :---: | :---: | :--- |
| **A1** | Fresh clone, no `.env`, `docker compose up --build` on port 3000 | OPEN | `4ced97e` | `scripts/verify_clean_start.sh` cloned without `.env`; Docker daemon unavailable on host |
| **A2** | Restart (`down` then `up` without `-v`) preserves data without duplicate seed | OPEN | `4ced97e` | Python-level restart/seed idempotency passes (`test_phase4.py`); live container restart skipped locally |
| **A3** | Fresh volume (`down -v` then `up`) initializes DB cleanly once | OPEN | `4ced97e` | Live Docker volume cycle skipped locally (Docker daemon down) |
| **A4** | Replace `chmod 777` with non-root user & writable `/app/data` | OPEN | `4ced97e` | `Dockerfile` updated to UID `10001` (`asha`) + `chown`; live container write test OPEN locally |
| **A5** | Port 3000 conflict guidance (`ports: "3001:3000"`) while container keeps 3000 | PASS | `4ced97e` | `Dockerfile` / `docker-compose.yml` keep 3000; README documents remapping |
| **A6** | Curl-free Python healthcheck & `start_period` (`20s`) | PASS | `4ced97e` | `Dockerfile` & `docker-compose.yml` use Python `urllib.request`, `start_period: 20s` |
| **A7** | `.gitattributes` LF line endings (`git ls-files --eol`) | PASS | `4ced97e` | `Dockerfile`, `scripts/demo.sh`, `scripts/verify_clean_start.sh` verified `i/lf w/lf` |
| **A8** | `linux/amd64` & `linux/arm64` dependency compatibility | PASS | `4ced97e` | PyPI wheel check confirmed `amd64` + `arm64` / pure-Python wheels across compiled packages |
| **A9** | Pinned `requirements.txt` & `pip-audit` vulnerability scan | FIXED | `4ced97e` | Pinned all 47 packages with `==`; upgraded `pip>=26.2`; `pip-audit` found 0 vulnerabilities |
| **A10** | `.dockerignore` excludes dev/secret files & final image size | OPEN | `4ced97e` | `.dockerignore` created & tested (`test_a10_*`); final Docker image size unmeasured locally |
| **A11** | Zero network runtime & zero external frontend URLs | PASS | `4ced97e` | Fallback extraction works offline; `test_a11_*` confirms 0 external CDN/font URLs |
| **A12** | Graceful `SIGTERM` shutdown within 10s (`stop_grace_period`) | OPEN | `4ced97e` | `stop_grace_period: 10s` set in Compose; live signal test skipped locally |
| **A13** | `tzdata` installed & invalid `APP_TIMEZONE` fallback with warning | FIXED | `4ced97e` | `get_app_tz()` logs warning and falls back to `Asia/Kolkata` (`test_a13_*`) |
| **A14** | `DEMO_MODE=false` + unset `ADMIN_TOKEN` locks API (`403`), keeps `/` up | PASS | `4ced97e` | Verified by `test_a14_*` |
| **A15** | GitHub Actions workflow runs `ruff`, `pytest`, and Docker verification | FIXED | `4ced97e` | `.github/workflows/verify.yml` runs lint, pytest, non-root `whoami == asha`, restart check |
| **B1** | Empty, whitespace, 1-char, missing/null `transcript` rejected `422` | PASS | `361c143` | Covered by `test_b1_extract_empty_and_missing_inputs` |
| **B2** | Very long transcripts (10k / 200k chars) & max request body size | FIXED | `361c143` | Enforced `5000`-char `transcript` limit (`422`) and `64 KB` body middleware (`413`) |
| **B3** | Emoji, ZWJ, RTL, mixed 4-script text, null bytes, control chars | FIXED | `361c143` | Null bytes rejected (`422`); control chars stripped; Unicode preserved (`test_b3_*`) |
| **B4** | SQLi, HTML `<script>`, template injection, CSV formulas | PASS | `361c143` | Parameterized SQL, escaped DOM, CSV leading-quote neutralization including leading spaces |
| **B5** | Implausible vitals (`0/0`, `300/200`, sys<dia, Hb `0`/`70`/`-3`) | FIXED | `361c143` | Implausible readings cleared with `plausibility_warnings` on extract and `422` on save |
| **B6** | Hindi/Malayalam/Tamil digits vs spoken number words | FIXED | `361c143` | Script digits (`१४०`, `൧൪൦`, `௧௪௦`) parse; spoken number words stay `None` (`test_b6_*`) |
| **B7** | Malformed, wrong-calendar (`2026-02-30`), extreme `next_visit_date` | FIXED | `361c143` | Strict `YYYY-MM-DD` bounded to `[today-365d, today+730d]` (`test_b7_*`) |
| **B8** | Bad JSON types, unknown extra fields, missing required fields | FIXED | `361c143` | Added `extra="forbid"` -> clean `422` (`test_b8_*`) |
| **B9** | `consent_given` / `confirmed` false or missing rejected `400` | PASS | `361c143` | Verified nothing saved & audit log unchanged (`test_b9_*`) |
| **B10** | Double-click / duplicate submit deduplication | FIXED | `361c143` | Unique `idempotency_key` + 10s fallback dedup returns `duplicate_ignored` (`test_b10_*`) |
| **B11** | Concurrent 20-thread saves and reads on SQLite | FIXED | `361c143` | WAL mode + `_DB_WRITE_LOCK` + `busy_timeout=10000` (`test_b11_*`) |
| **B12** | Missing, read-only, or corrupt DB handling | FIXED | `361c143` | Write-probe `/health` reports `"degraded"`; `sqlite3.Error` returns `503` (`test_b12_*`) |
| **B13** | HTTP 405 wrong method, bad JSON, `/api/*` 404 JSON | PASS | `361c143` | Verified in `test_b13_http_basics` |
| **B14** | Admin token constant-time check & whitespace rejection | FIXED | `361c143` | Uses `secrets.compare_digest`; whitespace-padded tokens rejected (`test_b14_*`) |
| **C1** | Negation handling across English, Hindi, Malayalam, Tamil | FIXED | `2a16254` | Clause-scoped negation matcher + preserves `"no fetal movement"` trigger (`test_c1_*`) |
| **C2** | Exact boundary thresholds (BP 139/89 vs 140/90, Hb 7.0 vs 6.9, 100.3 vs 100.4 F) | PASS | `2a16254` | Parametrized checks in `test_c2_exact_boundary_values` |
| **C3** | Celsius conversion (`38.0 C -> 100.4 F`) & non-ambiguous match | FIXED | `2a16254` | Explicit unit match only; never flags `"BP 102/70"` or `"38 weeks"` (`test_c3_*`) |
| **C4** | Newborn vs adult fever separation | PASS | `2a16254` | Verified in `test_c4_newborn_vs_adult_fever` |
| **C5** | Multiple simultaneous flags ordered without duplicates | PASS | `2a16254` | Verified in `test_c5_multiple_flags_ordered_no_duplicates` |
| **C6** | Missing vitals produce zero danger flags and no crash | PASS | `2a16254` | Verified in `test_c6_missing_vitals_safe` |
| **C7** | Non-diagnostic observation+action wording | PASS | `2a16254` | Verified zero diagnosis terms in `test_c7_no_diagnostic_words_in_any_rule` |
| **C8** | Deterministic repeatable danger output without network | PASS | `2a16254` | Verified in `test_c8_deterministic_repeated_runs` |
| **C9** | Review aid showing exact matched phrase/vital next to each flag | FIXED | `2a16254` | Added `danger_details` + `"Triggered by: ..."` badge on Review screen (`test_c9_*`) |
| **D1** | Timeout, 429, 500, DNS fail, bad JSON/schema, empty, safety block fallback | FIXED | `f96b8bf` | Falls back to `basic_rule_parser` and shows `#fallback-notice` (`test_d1_*`) |
| **D2** | Gemini HTTP/total timeout cap (`8s`) & retry limit (at most 1 retry) | FIXED | `f96b8bf` | `HttpOptions(timeout=3500)`, `HttpRetryOptions(attempts=2)`, `8.0s` executor cap (`test_d2_*`) |
| **D3** | Best-effort de-identification & restoration in all 4 scripts | FIXED | `f96b8bf` | Expanded spacing phones, Indic script name patterns, pronoun exclusions (`test_d3_*`) |
| **D4** | Gemini output range checks & deterministic-only danger evaluation | PASS | `f96b8bf` | Server re-validates vitals & computes danger flags deterministically (`test_d4_*`) |
| **D5** | Custom `GEMINI_MODEL` env var & invalid model fallback | PASS | `f96b8bf` | Verified in `test_d5_custom_and_invalid_gemini_model` |
| **D6** | API key redacted from logs, `/health`, and error strings | FIXED | `f96b8bf` | `_redact_secrets()` scrubs `AIza...` and active key (`test_d6_*`) |
| **D7** | Per-IP `/api/extract` quota rate limit (`30/min`, HTTP `429`) | FIXED | `f96b8bf` | Sliding-window limiter returns friendly `429` (`test_d7_extract_rate_limit_429`) |
| **E1** | XSS escaping across Visits, Flagged & expanded rows (`textContent`) | FIXED | `74e3d4f` | Replaced unsafe `innerHTML` in `symptoms`/`actions_taken`; verified via Playwright |
| **E2** | Speech error states (`not-allowed`, `no-speech`, `aborted`, `network`, `language-not-supported`) | FIXED | `74e3d4f` | Added `#speech-error-alert` feedback, mic reset, editable textarea preserved |
| **E3** | Rapid start/stop mic clicks never stick in Listening state | FIXED | `74e3d4f` | Added `isStarting`/`pendingStop` lock in `app/static/js/speech.js` |
| **E4** | Unsupported browser warning banner + manual typed end-to-end flow | PASS | `74e3d4f` | Verified with deleted `SpeechRecognition` in Playwright |
| **E5** | Offline banner, clear extract error, and automatic online recovery | PASS | `74e3d4f` | Verified via `context.set_offline(True/False)` in Playwright |
| **E6** | Browser reload mid-review resets consent and saves nothing | PASS | `74e3d4f` | Verified in Playwright (`test_section_e_browser_end_to_end`) |
| **E7** | Tab switching & `pageshow` consent reset | PASS | `74e3d4f` | Verified in Playwright (`test_section_e_browser_end_to_end`) |
| **E8** | Responsive widths `320px`, `375px`, `768px`, `1280px` & `>=44px` tap targets | FIXED | `74e3d4f` | Updated CSS grids (`minmax(min(...,100%),1fr)`) and `min-height: 44px`; verified zero overflow |
| **E9** | Labels on all inputs, keyboard focus, `aria-live`, `>=4.5:1` text contrast | FIXED | `74e3d4f` | Added `aria-live`, `role="tablist"`, `:focus-visible`, darkened muted/error colors |
| **E10** | `DD/MM/YYYY` formatting across UI and CSV Timestamp column | FIXED | `74e3d4f` | CSV now formats Timestamp & Next Due in `APP_TIMEZONE` as `DD/MM/YYYY` |
| **E11** | Long list performance (500 seeded visits) via pagination | FIXED | `74e3d4f` | Added client-side pagination (`50` per page) verified with 500 Playwright records |
| **E12** | Zero browser console errors/warnings across all tabs | FIXED | `74e3d4f` | Removed noisy `console.warn`/`console.error` on handled states; Playwright asserts `[]` |
| **F1** | Full git history scan for keys, tokens, `.env`, `.db` files | PASS | `c0ec0ac` | Scanned `git rev-list --all` for `AIza`, `sk-`, `.env`, `.db` -> zero leaks found |
| **F2** | `.env` & DB files excluded in `.gitignore` & `.dockerignore` | PASS | `c0ec0ac` | Verified by `test_f2_env_and_db_in_gitignore_and_dockerignore` |
| **F3** | `INFO` logs free of beneficiary names, phone numbers, transcripts | PASS | `c0ec0ac` | Verified by `test_f3_info_logs_contain_no_pii_or_transcripts` |
| **F4** | Security headers & strict `Content-Security-Policy` (no `'unsafe-inline'`) | FIXED | `c0ec0ac` | Moved all inline styles to CSS classes; added `nosniff`, `no-referrer`, `DENY`, strict CSP |
| **F5** | Restrictive same-origin CORS default | PASS | `c0ec0ac` | Verified no wildcard `Access-Control-Allow-Origin` header (`test_f5_*`) |
| **F6** | Immutable append-only `audit_logs` (no update/delete API or DB path) | PASS | `c0ec0ac` | Verified SQLite triggers reject `UPDATE`/`DELETE` and no mutating HTTP endpoints exist |
| **F7** | Visible `DEMO_MODE` & synthetic data notices + README explanation | PASS | `c0ec0ac` | Verified Playwright bounding box across tabs and README disclosure |
| **G1–G5, G7–G8** | Pitch-deck claims verified verbatim in codebase | PASS | `de57409` | Flow, consent/confirm, deterministic rules, de-id, browser audio, CSV/flagged/audit verified |
| **G6** | Zero-key fallback + env var table & language test status alignment | FIXED | `de57409` | Aligned README language status (`Tested by author: no`) and spoken-number caveat |
| **H1** | 40-case fallback & danger evaluation script + `docs/EVAL.md` | FIXED | `ca05a17` | Added `app/eval.py`; Danger Precision `95.8%`, Recall `92.0%` with honest misses |
| **H2** | Architecture diagram & dependency failure table in `docs/ARCHITECTURE.md` | FIXED | `ca05a17` | Added Mermaid `flowchart TD` and failure behavior matrix |
| **H3** | README 5-line quick start, CI badge, screenshots, next steps | FIXED | `ca05a17` | Captured 6 Playwright screenshots under `docs/screenshots/`, updated `README.md` |
| **H4** | Convenience startup script `scripts/demo.sh` | FIXED | `ca05a17` | Added LF `scripts/demo.sh` printing `http://localhost:3000` |
| **H5** | `/api/health` active engines, Python/app versions, rules engine & timezone | FIXED | `ca05a17` | Exposed `python_version` and `services.rules_engine` without secrets |

---

## 3. Behaviour Changes Made (Plain English)

1. **Non-root container execution & clean build context**: Switched `Dockerfile` from `chmod -R 777` to non-root user `asha` (UID `10001`), pinned all 47 Python packages, added `.dockerignore`, and added a warning + fallback to `Asia/Kolkata` when `APP_TIMEZONE` is invalid.
2. **Strict API validation & request size guard**: Rejected requests larger than `64 KB` (`413`), rejected transcripts over `5000` characters or containing null bytes (`422`), rejected unknown JSON fields (`422`), and clamped implausible blood pressure (`<50` or `>260` systolic, `<30` or `>160` diastolic, systolic `<=` diastolic), hemoglobin (`<1.5` or `>22.0`), and out-of-range dates.
3. **Database reliability & duplicate protection**: Enabled SQLite write serialization (`busy_timeout=10000` + lock), added a rolled-back write probe in `/health` returning `"degraded"` on read-only/corrupt DBs (`503` on writes), and added client/server `idempotency_key` deduplication so double-clicks save only once.
4. **Negation-aware danger rules & worker review aid**: Added clause-scoped negation checks in English, Hindi, Malayalam, and Tamil (while preserving absence triggers like `"no fetal movement"`), added Celsius temperature conversion, and added `Triggered by: ...` badges on the Review screen.
5. **Gemini safety caps, rate limit & key redaction**: Enforced a `3.5s` HTTP timeout, max `2` attempts (`1` retry), and an `8.0s` overall cap before falling back to the rule parser with a visible UI notice; added a `30/min` per-IP rate limit (`429`) on `/api/extract` and redacted keys from exception logs.
6. **Frontend XSS fix, speech errors, accessibility & pagination**: Replaced unsafe `innerHTML` insertion of symptoms/actions with safe DOM `textContent` construction, added targeted speech-error banners, prevented rapid mic double-click lockups, added `50`-row pagination for large visit lists, unified `DD/MM/YYYY` formatting in CSV timestamps, and raised contrast/tap target sizes (`>=44px`).
7. **Strict Content Security Policy & security headers**: Removed all inline `style` attributes and `.style` JS writes so the app runs under strict `Content-Security-Policy` (`default-src 'self'; script-src 'self'; style-src 'self'`).
8. **Observability, evaluation & documentation**: Added `app/eval.py` (`docs/EVAL.md`), `docs/ARCHITECTURE.md`, `scripts/demo.sh`, 6 Playwright UI screenshots, CI badge, and `python_version` / `rules_engine` fields in `/api/health`.

---

## 4. Known Limitations That Remain

- **Offline rule parser coverage gaps (`docs/EVAL.md`)**: On the 40-case synthetic fallback benchmark, Danger Precision is **95.8%** (1 false positive: `EN-07` where multiple comma-less/phrased negations triggered bleeding) and Recall is **92.0%** (2 false negatives from spoken-number words like `"one forty by ninety"` / `"ek sau chalis by nabbe"`). Certain native Indic script pregnancy phrases (`मास/महीने`, `മാസം`, `மாதம்`) also rely on Gemini or manual review-screen entry.
- **Best-effort de-identification**: Regex scrubbing (`app/deidentify.py`) removes standard phone formats and common patterned names in 4 scripts, but cannot guarantee removal of unformatted names or nicknames before optional Gemini calls.
- **Browser Web Speech dependency & author device testing**: Live browser microphone transcription still sends audio to the browser vendor's speech service and remains marked `Tested by author: no` in `README.md` until tested on the author's target Android Chrome device.
- **Bind-mount ownership in non-root Docker**: Switching to UID `10001` (`asha`) works seamlessly with Docker named volumes (`asha_data:/app/data`), whereas host bind-mounts must allow writes by UID `10001`.
- **Single-process in-memory rate limiter**: The `30/min` per-IP `/api/extract` limiter is process-local (appropriate for single-container Hackathon/pilot deployment, not shared across multi-worker replicas).

---

## 5. Commands Run & Test Counts

- **Baseline before QA pass**: `pytest -v` -> **41 passed**
- **Commands executed after Section H**:
  - `.\.venv\Scripts\ruff.exe check .` -> `All checks passed!` (exit `0`)
  - `.\.venv\Scripts\pytest.exe -v` -> **161 passed** (`0` failed, `0` skipped)
  - `.\.venv\Scripts\python.exe -m app.eval` -> Evaluated `40` cases | Danger Precision=`95.8%`, Recall=`92.0%` -> wrote `docs/EVAL.md`
  - `pip-audit --vulnerability-service osv` (against `requirements.txt` inside `.venv`) -> `No known vulnerabilities found`
  - `git ls-files --eol Dockerfile scripts/demo.sh scripts/verify_clean_start.sh` -> all `i/lf w/lf`
  - `git rev-list --all` secrets/`AIza`/`sk-`/`.env`/`.db` scan -> zero leaks found
  - `scripts/verify_clean_start.sh .` (via Git Bash) -> Cloned clean repo with zero `.env`, failed at step 3 (`docker compose up -d`) because Docker Desktop daemon pipe was unavailable on host.

---

## 6. Items Skipped or Unsure (with Reasons)

- **`A1, A2, A3, A4 (runtime volume write check), A10 (final built image size), A12 (SIGTERM graceful stop)`**: Skipped live local execution because the Docker Desktop Linux engine (`//./pipe/dockerDesktopLinuxEngine`) was not running in this Windows environment. **Mitigation**: `A15` runs `docker compose up -d --build`, `/health`, `/`, non-root `whoami == asha`, restart persistence, and `docker compose down -v` automatically on GitHub Actions Ubuntu runners (`verify.yml`).
- **`A8` live `docker buildx --platform linux/arm64` build**: Could not execute a multi-arch container build locally without Docker daemon; verified compatibility statically by querying PyPI JSON metadata for every compiled package in `requirements.txt` and confirming `manylinux_*_aarch64` / `x86_64` or `py3-none-any` wheels exist for Python 3.11.
- **`EN-07` false positive left unmasked in `app/eval.py`**: One multi-negation English sentence (`"no bleeding, no headache..."`) surfaced an edge-case false positive in `docs/EVAL.md`; left honestly documented rather than tuning rules purely against the benchmark.
