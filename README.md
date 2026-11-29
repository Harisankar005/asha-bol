# ASHA Bol (आशा बोल)

[![Verify Clean Start & QA](https://github.com/Harisankar005/asha-bol/actions/workflows/verify.yml/badge.svg)](https://github.com/Harisankar005/asha-bol/actions/workflows/verify.yml)

**Try in 30 seconds (zero `.env`, zero API keys):**
```bash
git clone https://github.com/Harisankar005/asha-bol.git && cd asha-bol
docker compose up        # open http://localhost:3000  (or run: ./scripts/demo.sh)
```

A voice-first home-visit companion prototype designed for India's frontline community health workers (**ASHA** and **Anganwadi** workers). Workers speak a visit note naturally in Hindi, Malayalam, Tamil, or Indian English; ASHA Bol transcribes speech, extracts structured visit details, evaluates a **deterministic danger-sign checklist**, displays a review screen requiring explicit worker confirmation and beneficiary consent, and stores confirmed records locally in SQLite.

> **IMPORTANT CLINICAL NOTICE:**  
> *Illustrative checklist, must be validated by a clinician before any real use. This tool does not diagnose.*  
> **Demo only: synthetic data, do not enter real patient information.**

### Documentation & Visual Tour

- [Architecture & Failure Handling (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md)
- [40-Case Offline Eval Report (`docs/EVAL.md`)](docs/EVAL.md)
- [QA & Hardening Report (`docs/QA_REPORT.md`)](docs/QA_REPORT.md)

| Consent Gate | Danger-Flagged Review Screen | Visits & Due Follow-ups |
| :---: | :---: | :---: |
| ![Consent Screen](docs/screenshots/01_consent.png) | ![Review Screen](docs/screenshots/03_review_danger.png) | ![Visits List](docs/screenshots/04_visits_due.png) |

---

## One-Command Quick Start

ASHA Bol is designed to start from a clean clone with **no `.env` file and zero API keys**:

```bash
docker compose up
# or run the convenience script:
./scripts/demo.sh
```

Once started, open your browser at:  
**[http://localhost:3000](http://localhost:3000)**

> **Port 3000 already in use?** Change `ports:` in `docker-compose.yml` from `"3000:3000"` to `"3001:3000"` and open `http://localhost:3001`. The container continues listening on port `3000` internally.

### Verification Script
To automatically test a clean clone startup with zero `.env`:
```bash
bash scripts/verify_clean_start.sh
```

---

## Environment Variables

Copy `.env.example` to `.env` if you wish to customize behavior, or run with defaults:

| Variable | Default | Description |
| :--- | :--- | :--- |
| `PORT` | `3000` | Server port exposed by FastAPI and Docker Compose. |
| `APP_TIMEZONE` | `Asia/Kolkata` | Timezone used for due/overdue follow-up calculation and seeded dates. |
| `DATABASE_URL` | `sqlite:///./data/asha_bol.db` | SQLite persistence path inside the container volume. |
| `DEMO_MODE` | `true` (in Compose) / `false` (in code) | When `true`, seeds 7 synthetic visits on empty startup and unlocks `/api/visits`, `/api/export.csv`, `/api/seed`, and `/api/audit-logs` without a token. When `false` with no `ADMIN_TOKEN`, those endpoints return `403 Forbidden` while `/` and `/health` remain accessible. |
| `ADMIN_TOKEN` | *(empty)* | Required via `X-Admin-Token` header for admin/export endpoints when `DEMO_MODE=false`. |
| `GEMINI_API_KEY` | *(empty)* | Optional Google Gemini API key. If unset, the app displays `"Gemini key not set, using basic parser"` and uses the local deterministic parser. |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model ID used when `GEMINI_API_KEY` is provided. |
| `RATE_LIMIT_PER_MINUTE` | `30` | Maximum `/api/extract` calls per IP address per minute before HTTP `429`. |
| `TRUST_PROXY_HEADERS` | `false` | When `true`, uses the first IP in `X-Forwarded-For` for rate limiting behind a reverse proxy. |

---

## Architecture

- **Single Service**: FastAPI (Python 3.11) serving static plain HTML/CSS/JS frontend (zero build step) and JSON REST endpoints.
- **Speech-to-Text (`app/static/js/speech.js`)**: Wraps the browser's Web Speech API behind a modular `SpeechRecognitionAdapter` with rapid-repeat mobile deduplication.
- **Best-Effort De-identification (`app/deidentify.py`)**: Before sending transcripts to Gemini, detected beneficiary names and phone numbers are scrubbed into placeholders (`[BENEFICIARY_NAME]`, `[PHONE_NUMBER]`) and restored locally after extraction.
- **Dual Extraction (`app/extractor.py`)**:
  - Uses `google-genai` structured JSON schema output when `GEMINI_API_KEY` is configured.
  - Falls back automatically to a deterministic multilingual rule-based parser when no key is present or if Gemini errors/times out.
- **Deterministic Danger-Sign Rules (`app/danger_rules.py`)**: Evaluates strictly non-LLM rules against extracted vitals and symptoms.
- **Persistence (`app/database.py`)**: Local SQLite database stored in a Docker volume (`asha_data:/app/data`), enforcing explicit `consent_given` and `confirmed` gates plus immutable `audit_logs`. CSV export neutralizes spreadsheet formula injection (`=`, `+`, `-`, `@`, `\t`, `\r`).

---

## How the Deterministic Danger-Sign Checklist Works

All triage flags are computed by standalone Python rules (never generated by an LLM), phrased as **observations plus frontline referral actions** without diagnostic claims:

1. **Blood Pressure Threshold**: Flags if systolic $\ge 140$ mmHg OR diastolic $\ge 90$ mmHg.
2. **Heavy Vaginal Bleeding**: Flags bleeding keywords across English, Hindi, Malayalam, and Tamil.
3. **Neurological Signs**: Flags reported convulsions/fits or severe headache paired with blurred vision.
4. **Reduced or Absent Fetal Movement**: Flags reduced/absent fetal movement reports.
5. **High Fever**: Flags observed temperatures $\ge 100.4^\circ\text{F}$ or febrile symptoms in newborns/children.
6. **Low Hemoglobin Threshold**: Flags hemoglobin values below `VERY_LOW_HEMOGLOBIN_THRESHOLD` (`7.0 g/dL`).

---

## Language Support & Browser Testing

Web Speech API behavior varies across operating systems and browsers (Google Chrome or Microsoft Edge required; HTTPS required outside `localhost`).

| Language | BCP-47 Code | Parser Fallback Coverage | Tested by author | Offline voice |
| :--- | :--- | :--- | :--- | :--- |
| **Indian English** | `en-IN` | Yes (Rule & Gemini) | no | not tested by author |
| **Hindi** | `hi-IN` | Yes (Devanagari, Hinglish & Hindi numerals) | no | not tested by author |
| **Malayalam** | `ml-IN` | Yes (Malayalam, Manglish & Malayalam numerals) | no | not tested by author |
| **Tamil** | `ta-IN` | Yes (Tamil, Tanglish & Tamil numerals) | no | not tested by author |

*(Note: Live browser speech recognition must be tested by the author on target devices. Spoken-number words such as `"one forty"` or `"ek sau chalis"` are left empty rather than guessed in fallback mode; use the editable transcript box or manual fields whenever needed.)*

---

## Offline behaviour

ASHA Bol clearly distinguishes **browser internet loss** (e.g., field connectivity drop while running against the local Docker/localhost server) from **server unavailability**:

- **Works offline (with local/localhost server reachable):**
  - The PWA shell (`/` and `/static/*`) loads from Service Worker cache when offline (network-first; `/api/*` and `/health` are never cached).
  - You can type or edit notes in the visit transcript box (any partial text already typed is preserved across offline/online transitions).
  - Extraction (deterministic rule-based parser & danger-sign checks), step-3 review, confirmation, and saving/reading visits in SQLite continue to work end-to-end.
  - Progressive-enhancement **"Use offline voice"** toggle appears **only** when the browser exposes `SpeechRecognition.available` and supports on-device `processLocally`; language pack availability and downloads are verified at runtime per language.
- **Does not work offline:**
  - Standard browser Web Speech voice dictation requires internet connectivity; when offline (without a verified on-device pack), the mic button is disabled with a calm notice, focus moves to the transcript box, and normal operation resumes automatically when back online.
  - Gemini cloud structured extraction requires internet access.
  - If the backend server itself cannot be reached when extracting or saving, ASHA Bol keeps your typed note in the box and prompts you to retry once connected (there is no offline write/sync queue).

---

## Limitations and Next Steps

### Limitations
- **Illustrative Thresholds**: Clinical thresholds in `app/danger_rules.py` are illustrative for prototype demonstration only and must be validated by clinicians before any field deployment.
- **Best-Effort De-identification**: Pattern-based PII scrubbing (`app/deidentify.py`) is best-effort and may not catch unusual name formats. **Never enter real patient data.**
- **Third-Party Audio Processing**: Browser Web Speech API sends microphone audio to the browser vendor's cloud speech recognition service (e.g., Google Speech services in Chrome).
- **Synthetic Data & Open Demo Mode**: Seed data (`python -m app.seed`) uses clearly labeled fictional records with dates computed relative to today (`APP_TIMEZONE=Asia/Kolkata`). `docker-compose.yml` sets `DEMO_MODE=true` by default so evaluators can immediately view the seeded Visits list, Flagged Cases, and CSV export without configuring `ADMIN_TOKEN`. Set `DEMO_MODE=false` and set `ADMIN_TOKEN` to lock `/api/visits`, `/api/visits/flagged`, `/api/visits/due`, `/api/export.csv`, and `/api/audit-logs`.
- **Offline Rule Parser Bounds**: As documented in [docs/EVAL.md](docs/EVAL.md) (40-case eval: 100.0% danger precision, 92.0% danger recall), spoken number words (e.g., `"one forty by ninety"`) and certain native-script phrases rely on Gemini or manual worker entry rather than guessing.
- **Negation Scope & Review Aid**: The deterministic checklist supports clause-scoped negations in English, Hindi, Malayalam, and Tamil, and displays the exact matched value/phrase (`Triggered by: ...`) on the Review screen so workers can inspect and correct false positives before confirming.
- **Container Volume Permissions**: `Dockerfile` runs as non-root user `asha` (UID `10001`) and sets `chown -R asha:asha /app` so Docker initializes named volume `asha_data:/app/data` with non-root ownership. If you bind-mount a host folder instead of a named volume, ensure that folder is writable by UID `10001`.

### Next Steps
- Complete device-level browser voice testing (`en-IN`, `hi-IN`, `ml-IN`, `ta-IN`) on target Android Chrome phones and update the "Tested by author" column above.
- Replace browser Web Speech API with an on-device ASR model (e.g., Whisper / IndicConformer) for offline rural connectivity and strict audio privacy.
- Review and sign off on NHM/RMNCH+A danger thresholds with supervising medical officers prior to pilot field testing.

---

## Running Tests

Run the full automated unit and integration test suite:

```bash
# Locally (in virtual environment)
pytest -v

# Linter
ruff check .
```

---

## 3-Minute Demo Flow

1. **Consent & Main Screen**: Open `http://localhost:3000`, note the `"Gemini key not set, using basic parser"` and `"Demo only: synthetic data"` banners, and check the beneficiary verbal consent confirmation, then click **Confirm consent & continue**.
2. **Normal Visit**: Speak or click **Normal ANC (BP 118/76)**:  
   `"Sunita, 8 months pregnant, BP 118 by 76, iron tablets given, next visit in two weeks"`  
   Click **Extract & check danger signs**, inspect fields, and click **Confirm & save visit**.
3. **Danger-Sign Visit**: Speak or click the Hindi prompt:  
   `"Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai"`  
   Observe the red danger alert banner with observation-action reasons and `Triggered by:` evidence chips, then confirm save.
4. **Visits, Due Follow-ups & Supervisor Tabs**: Expand saved visits in **2. Visits**, review **Follow-ups due today or overdue**, open **3. Flagged**, and click **Download CSV file** in **4. Export & data**.

---

## License

MIT License — see [LICENSE](LICENSE).
