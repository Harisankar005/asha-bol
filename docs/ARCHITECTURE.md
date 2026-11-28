# ASHA Bol Architecture

ASHA Bol separates **language understanding** (browser speech + optional Gemini extraction) from **clinical threshold evaluation** (100% deterministic checklist) and **record storage** (confirm-before-save into local SQLite with an immutable audit trail).

## End-to-End Request Flow

```mermaid
flowchart TD
    Worker["ASHA Worker Browser (Consent Gate + Web Speech API or Typed Note)"] -->|"POST /api/extract (transcript, language)"| RateLimit["FastAPI Middleware (64 KB Body Cap + 30/min Extract Rate Limit)"]
    RateLimit --> Branch{"GEMINI_API_KEY configured?"}
    Branch -->|"Yes"| DeID["Best-Effort De-Identification (Regex Phone & Multilingual Name Scrubbing)"]
    DeID -->|"Scrubbed Text Only (3.5s HTTP / 8s Total Cap)"| Gemini["Google Gemini API (Structured JSON Schema)"]
    Gemini -->|"Success"| Sanitize["Server Plausibility Check (BP, Hb, Date Bounds)"]
    Gemini -->|"Timeout / Error / Invalid JSON"| Fallback["Offline Rule-Based Fallback Parser + Fallback Notice"]
    Branch -->|"No"| Fallback
    Fallback --> Sanitize
    Sanitize --> Danger["Deterministic Danger Checklist (Negation-Aware Multilingual Rules, No LLM)"]
    Danger -->|"Preview Only (Nothing Saved Yet)"| Review["Worker Review & Edit Screen + Confirm Checkbox"]
    Review -->|"POST /api/visits (consent_confirmed + idempotency_key)"| DB["Local SQLite Database (WAL Mode + Write Lock + Append-Only Audit Log)"]
```

## Storage & Access Boundaries

- **Container user**: Non-root UID `10001` (`asha`) owns `/app` and `/app/data`.
- **Database tables**:
  - `visits`: Confirmed beneficiary records, danger flags, `next_visit_date`, and unique `idempotency_key`.
  - `audit_logs`: Append-only lifecycle events (`VISIT_CREATED`, `SYSTEM_SEED`) protected by SQLite triggers that block `UPDATE` and `DELETE`.
- **Security & privacy headers**: Strict `Content-Security-Policy` (`default-src 'self'; script-src 'self'; style-src 'self'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`.

## What Happens If a Dependency Fails

| Dependency | Failure Mode | App Behavior | User Impact |
| :--- | :--- | :--- | :--- |
| **Browser Web Speech API** | Unsupported browser, mic denied, or network error | Shows targeted alert (`#speech-error-alert`) and keeps manual textarea active | Worker can type or paste the visit note directly without losing flow |
| **Gemini API Key Missing** | `GEMINI_API_KEY` unset on clean clone | Skips external call; runs local `parse_rule_based` + displays non-blocking notice | App works out-of-the-box; spoken number words may need manual review |
| **Gemini API Network / Quota / Timeout** | >3.5s HTTP timeout, >8s total timeout, 429/5xx, or bad JSON | Catches error, logs sanitized warning (keys redacted), falls back to rule parser + shows `#fallback-notice` | Extraction completes reliably; worker verifies all fields before saving |
| **Internet / Network Offline** | Client offline (`navigator.onLine === false`) or fetch fails | Blocks `/api/extract` with clear offline error; preserves textarea draft and auto-recovers on `online` | No lost transcript; worker waits for signal or retries |
| **SQLite Write Lock / Corruption** | Concurrent save or unwritable DB | Write mutex + `busy_timeout=10000` handles concurrency; read-only/corrupt DB returns HTTP `503` and `"degraded"` on `/health` | Duplicate clicks are safely ignored (`idempotency_key`); health check alerts monitor |
