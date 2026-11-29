"""Extraction service for ASHA Bol.

Provides dual-engine extraction:
1. Google Gemini via google-genai SDK with JSON schema (when GEMINI_API_KEY is configured).
   Includes pre-flight de-identification of PII (names, phone numbers) and local restoration.
2. Robust deterministic rule-based parser handling English, Hindi, Malayalam, Tamil
   (native and romanised scripts) as a fallback when no key is set or upon API failure.
"""

import concurrent.futures
import json
import logging
import re
from datetime import date, timedelta
from typing import Any

from app.config import get_app_now, settings
from app.danger_rules import _find_non_negated_match, evaluate_danger_signs_detailed
from app.deidentify import deidentify_transcript, restore_extracted_name

logger = logging.getLogger(__name__)

# JSON schema for Gemini structured output
GEMINI_VISIT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "beneficiary_name": {
            "type": "STRING",
            "description": "Exact name of beneficiary from transcript, or empty string if not mentioned. Never guess."
        },
        "beneficiary_type": {
            "type": "STRING",
            "enum": ["pregnant woman", "newborn", "child", "other"],
            "description": "Category of beneficiary based on context"
        },
        "visit_type": {
            "type": "STRING",
            "description": "Type of health visit, e.g. Antenatal Care (ANC), Postnatal Care (PNC), Newborn Care, Routine"
        },
        "pregnancy_months": {
            "type": "INTEGER",
            "description": "Gestational age in months (1-9), or null if not pregnant/not mentioned"
        },
        "bp_systolic": {
            "type": "INTEGER",
            "description": "Systolic blood pressure in mmHg (e.g. 120 from 120/80 or 120 by 80), or null if not recorded"
        },
        "bp_diastolic": {
            "type": "INTEGER",
            "description": "Diastolic blood pressure in mmHg (e.g. 80 from 120/80 or 120 by 80), or null if not recorded"
        },
        "hemoglobin": {
            "type": "NUMBER",
            "description": "Hemoglobin level in g/dL, or null if not recorded"
        },
        "symptoms": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
            "description": "List of clinical symptoms or complaints mentioned"
        },
        "actions_taken": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
            "description": "List of interventions, medications (IFA/calcium), advice, or referrals given"
        },
        "next_visit_date": {
            "type": "STRING",
            "description": "Estimated follow-up date (YYYY-MM-DD) or duration (e.g. in 2 weeks), or null if not mentioned"
        }
    },
    "required": ["beneficiary_name", "beneficiary_type", "symptoms", "actions_taken"]
}

# ---------------------------------------------------------------------------
# Fallback Rule-Based Parser (Deterministic & Multilingual)
# ---------------------------------------------------------------------------

def parse_rule_based(transcript: str, language: str = "hi-IN") -> dict[str, Any]:
    """Deterministic extractor for Hindi, Malayalam, Tamil, and English mixes.
    
    Adheres strictly to the rule: Missing fields stay empty. Never guess.
    """
    text = (transcript or "").strip()
    lower_text = text.lower()

    # 1. Beneficiary Type & Pregnancy Months
    beneficiary_type = "other"
    pregnancy_months: int | None = None
    visit_type = "Routine Community Visit"

    # Months pattern: "8 months pregnant", "5 months", "8 maheene", "8 maasam", "8 maatham"
    preg_month_match = re.search(
        r'(\d{1,2})\s*(?:months?|month|maheene|mahine|maasam|maatham|tingal)\s*(?:pregnant|garbhvati|garbham|karppam)?', 
        lower_text
    )
    if preg_month_match:
        try:
            m = int(preg_month_match.group(1))
            if 1 <= m <= 10:
                pregnancy_months = m
                beneficiary_type = "pregnant woman"
                visit_type = "Antenatal Care (ANC)"
        except ValueError:
            pass

    # Check for pregnant keywords
    if "pregnant" in lower_text or "garbhvati" in lower_text or "garbham" in lower_text or "karppam" in lower_text or "anc" in lower_text:
        beneficiary_type = "pregnant woman"
        visit_type = "Antenatal Care (ANC)"
    elif "newborn" in lower_text or "navjat" in lower_text or "pashu" in lower_text or "kutti" in lower_text or "kuzhandhai" in lower_text or "shishu" in lower_text or "baby" in lower_text:
        beneficiary_type = "newborn"
        visit_type = "Newborn / Child Health Visit"
    elif "child" in lower_text or "baccha" in lower_text or "bacha" in lower_text or "balak" in lower_text:
        beneficiary_type = "child"
        visit_type = "Child Health & Nutrition"

    # 2. Blood Pressure (e.g. "BP 130 by 90", "150/100", "BP १४० by ९०")
    # Capture even implausible readings (0/0, 300/200, -120/80, 80/120, 120.5/80) so validator warns instead of silent accept.
    bp_systolic: int | float | str | None = None
    bp_diastolic: int | float | str | None = None

    bp_patterns = [
        r'(?:bp|blood\s*pressure)\s*(?:is|hai|:|=)?\s*(-?\d{1,3}(?:\.\d+)?)\s*(?:/|by|over|\s+)\s*(-?\d{1,3}(?:\.\d+)?)',
        r'\b(\d{2,3})\s*(?:/|by)\s*(\d{2,3})\b(?!\s*/)',
    ]
    for pat in bp_patterns:
        bp_match = re.search(pat, lower_text)
        if bp_match:
            s_raw, d_raw = bp_match.group(1), bp_match.group(2)
            bp_systolic = float(s_raw) if "." in s_raw else int(s_raw)
            bp_diastolic = float(d_raw) if "." in d_raw else int(d_raw)
            break

    # 3. Hemoglobin (e.g. "Hb 10.5", "hemoglobin 6.8", "Hb 70", "Hb -3")
    hemoglobin: float | str | None = None
    hb_match = re.search(
        r'(?:hb|hemoglobin|haemoglobin|blood count)\s*(?:is|hai|aayi|:|=)?\s*(-?\d{1,3}(?:\.\d{1,2})?)',
        lower_text,
    )
    if hb_match:
        try:
            hemoglobin = float(hb_match.group(1))
        except ValueError:
            pass

    # 4. Beneficiary Name Extraction (NEVER guess: only extract if clearly named)
    beneficiary_name = ""
    # "Radha ka BP", "Sunita, 8 months", "Newborn child Priya has", "Name is Sunita"
    name_patterns = [
        r'(?:(?:newborn|child|baby|infant|shishu|kutti|kuzhandhai)\s+)+([A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]+)',
        r'^([A-Z][a-zA-Z]+)(?:,|\s+is|\s+has|\s+\d)',
        r'([A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]+)\s+(?:ka|ki|ko|ke|ude|yin)\s+(?:bp|visit|checkup|sar|fever)',
        r'(?:name|beneficiary|naam|peru|peyar)\s*(?:is|hai|aayi|:|-)?\s*([A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]+)'
    ]
    for pat in name_patterns:
        name_match = re.search(pat, text, re.IGNORECASE)
        if name_match:
            cand = name_match.group(1).strip()
            # Reject vitals or common medical words
            if cand.lower() not in [
                "bp", "blood", "month", "months", "visit", "today", "yesterday", 
                "fever", "sugar", "pregnant", "child", "newborn", "sar", "sar mein",
                "normal", "high", "low", "anc", "pnc", "baby", "infant", "doctor", "asha"
            ] and not cand.isdigit():
                beneficiary_name = cand
                break

    # 5. Symptoms Extraction (grouped across all 4 supported languages, respecting negation)
    symptoms: list[str] = []
    fetal_normal = any(
        ok in lower_text
        for ok in ("fetal movement is normal", "normal fetal movement", "kicking actively", "movement is normal")
    )

    absent_fetal_phrases = (
        "no fetal movement",
        "absent fetal movement",
        "no movement",
        "baby not moving",
        "bacha hil nahi raha",
        "ilakkamilla",
        "asavu illai",
        "बच्चा हिल नहीं रहा",
        "കുട്ടി അനങ്ങുന്നില്ല",
        "குழந்தை அசைவு இல்லை",
    )
    reduced_fetal_phrases = [
        "reduced fetal movement",
        "reduced movement",
        "hilchal kam",
        "movement kam",
        "ചലനം കുറവ്",
        "कम हिलना",
        "குறைந்த அசைவு",
    ]
    if not fetal_normal and any(phrase in lower_text for phrase in absent_fetal_phrases):
        symptoms.append("Absent fetal movement")
    elif _find_non_negated_match(transcript, reduced_fetal_phrases):
        symptoms.append("Reduced fetal movement")

    symptom_groups: list[list[tuple[list[str], str]]] = [
        [
            (["severe headache", "tez sir dard", "तेज सिर दर्द", "കടുത്ത തലവേദന", "கடுமையான தலைவலி"], "Severe headache"),
            (["headache", "sar mein dard", "sar dard", "thala vedhana", "thalai vali", "सिर दर्द", "തലവേദന", "தலைவலி"], "Headache"),
        ],
        [
            (["blurred vision", "dim vision", "blur", "dhundhla dikh raha hai", "dhundhla", "kazhcha kuraivu", "dristi kuraivu", "धुंधला", "കാഴ്ച മങ്ങൽ", "பார்வை மங்கல்"], "Blurred vision"),
        ],
        [
            (["fever 102"], "High fever (102°F)"),
            (["fever 101"], "Fever (101°F)"),
            (["high fever", "severe fever", "tez bukhar", "kaduvaana kaichal", "koodiya pani", "तेज बुखार", "കടുത്ത പനി", "கடும் காய்ச்சல்"], "High fever"),
            (["fever", "bukhar", "pani", "kaichal", "बुखार", "പനി", "காய்ச்சல்"], "Fever"),
        ],
        [
            (["heavy bleeding", "vaginal bleeding", "bleeding", "rakthasravam", "raktham pokku", "raththa pokku", "khoon behna", "khoon aa raha", "bahut khoon", "रक्तस्राव", "खून", "രക്തസ്രാവം", "இரத்தப்போக்கு"], "Vaginal bleeding"),
        ],
        [
            (["convulsion", "convulsions", "seizure", "fits", "fit", "daura", "valivu", "kaaka valippu", "दौरा", "അപസ്മാരം", "വലിപ്പ്", "வலிப்பு"], "Convulsions / Fits"),
        ],
        [
            (["pedal edema", "swelling", "soojan", "sujan", "सूजन", "വീക്കം", "வீக்கம்"], "Pedal edema / swelling"),
        ],
    ]
    for group in symptom_groups:
        for keywords, canonical_symptom in group:
            if _find_non_negated_match(transcript, keywords):
                if canonical_symptom not in symptoms:
                    symptoms.append(canonical_symptom)
                break

    # 6. Actions Taken (deduplicated per canonical action group)
    actions_taken: list[str] = []
    action_groups: list[list[tuple[str, str]]] = [
        [
            ("iron tablets given", "Iron & Folic Acid (IFA) tablets distributed"),
            ("iron tablets", "Iron & Folic Acid (IFA) tablets distributed"),
            ("ifa tablets", "Iron & Folic Acid (IFA) tablets distributed"),
            ("iron and folic acid", "Iron & Folic Acid (IFA) tablets distributed"),
            ("folic acid", "Iron & Folic Acid (IFA) tablets distributed"),
        ],
        [
            ("calcium tablets", "Calcium supplements provided"),
            ("calcium", "Calcium supplements provided"),
        ],
        [
            ("paracetamol syrup advised", "Paracetamol syrup advised"),
            ("paracetamol syrup", "Paracetamol syrup advised"),
            ("paracetamol", "Paracetamol given/advised"),
        ],
        [
            ("breast feeding well", "Breastfeeding monitored and encouraged"),
            ("breastfeeding well", "Breastfeeding monitored and encouraged"),
            ("breast feeding", "Breastfeeding counselled"),
            ("breastfeeding", "Breastfeeding counselled"),
        ],
        [
            ("referred to phc", "Referred to Primary Health Centre (PHC)"),
            ("referred to hospital", "Referred to hospital"),
            ("hospital referral", "Advised hospital referral"),
            ("referred", "Referral initiated"),
            ("hospital", "Advised hospital visit"),
        ],
        [("diet", "Nutritional diet counselling provided")],
        [("rest", "Adequate bed rest advised")],
    ]
    for group in action_groups:
        for trigger, act_text in group:
            if re.search(rf"\b{re.escape(trigger)}\b", lower_text):
                if act_text not in actions_taken:
                    actions_taken.append(act_text)
                break

    # 7. Next Visit Date (computed in APP_TIMEZONE)
    next_visit_date: str | None = None
    today = get_app_now()
    if "two weeks" in lower_text or "2 weeks" in lower_text or "do hafte" in lower_text:
        next_visit_date = (today + timedelta(days=14)).strftime("%Y-%m-%d")
    elif "one week" in lower_text or "1 week" in lower_text or "ek hafta" in lower_text:
        next_visit_date = (today + timedelta(days=7)).strftime("%Y-%m-%d")
    elif "one month" in lower_text or "1 month" in lower_text or "ek mahina" in lower_text:
        next_visit_date = (today + timedelta(days=30)).strftime("%Y-%m-%d")

    return {
        "beneficiary_name": beneficiary_name,
        "beneficiary_type": beneficiary_type,
        "visit_type": visit_type,
        "pregnancy_months": pregnancy_months,
        "bp_systolic": bp_systolic,
        "bp_diastolic": bp_diastolic,
        "hemoglobin": hemoglobin,
        "symptoms": symptoms,
        "actions_taken": actions_taken,
        "next_visit_date": next_visit_date,
        "raw_transcript": transcript,
        "language": language,
    }


# ---------------------------------------------------------------------------
# Google Gemini Extraction (Current official google-genai SDK)
# ---------------------------------------------------------------------------

GEMINI_TOTAL_TIMEOUT_SECONDS = 8.0
GEMINI_ATTEMPT_TIMEOUT_MS = 3500
GEMINI_MAX_ATTEMPTS = 2


def _redact_secrets(text: str) -> str:
    """Scrubs API keys (AIza... or configured key) before logging errors."""
    if not text:
        return ""
    scrubbed = re.sub(r"AIza[0-9A-Za-z\-_]{10,}", "[REDACTED_KEY]", text)
    if settings.gemini_api_key:
        scrubbed = scrubbed.replace(settings.gemini_api_key, "[REDACTED_KEY]")
    return scrubbed


def _call_gemini_sync(deidentified_text: str) -> dict[str, Any]:
    from google import genai
    from google.genai import types

    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=GEMINI_ATTEMPT_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(
                attempts=GEMINI_MAX_ATTEMPTS,
                initial_delay=0.5,
                max_delay=1.0,
            ),
        ),
    )

    prompt = (
        "You are an expert medical scribe for Indian frontline health workers (ASHA/Anganwadi). "
        "Extract structured health visit data from the following spoken note. "
        "Strict rules: "
        "1. Never guess any name or vital signs. If not mentioned or uncertain, leave as empty string or null. "
        "2. If the text mentions [BENEFICIARY_NAME], keep '[BENEFICIARY_NAME]' as beneficiary_name. "
        "3. Interpret Hindi, Malayalam, Tamil, or Indian English terms accurately.\n\n"
        f'Spoken Note: "{deidentified_text}"'
    )

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=GEMINI_VISIT_SCHEMA,
            temperature=0.1,
        ),
    )

    # Accessing response.text can raise ValueError if safety-blocked or empty
    raw_text = response.text
    if not raw_text or not raw_text.strip():
        raise ValueError("Gemini returned an empty or safety-blocked response.")

    extracted_dict = json.loads(raw_text)
    if not isinstance(extracted_dict, dict):
        raise ValueError("Gemini response JSON root is not an object.")

    # Schema structural validation: reject malformed responses so fallback parser handles them
    required_keys = {"beneficiary_name", "beneficiary_type", "symptoms", "actions_taken"}
    if not required_keys.issubset(extracted_dict.keys()):
        raise ValueError("Gemini JSON missing required schema keys.")
    if not isinstance(extracted_dict["symptoms"], list) or not isinstance(extracted_dict["actions_taken"], list):
        raise ValueError("Gemini JSON symptoms/actions_taken must be arrays.")

    # Never trust model-supplied danger flags
    extracted_dict.pop("danger_flags", None)
    extracted_dict.pop("danger_reasons", None)
    return extracted_dict


def parse_with_gemini(transcript: str, language: str = "hi-IN") -> dict[str, Any]:
    """Calls Gemini API using google-genai with JSON schema, de-identification, and 8s total timeout cap."""
    deidentified_text, mapping = deidentify_transcript(transcript)

    executor = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    future = executor.submit(_call_gemini_sync, deidentified_text)
    try:
        extracted_dict = future.result(timeout=GEMINI_TOTAL_TIMEOUT_SECONDS)
    except concurrent.futures.TimeoutError as exc:
        future.cancel()
        raise TimeoutError(
            f"Gemini request exceeded {GEMINI_TOTAL_TIMEOUT_SECONDS}s total timeout."
        ) from exc
    finally:
        executor.shutdown(wait=False, cancel_futures=True)

    # Restore original name locally
    restored = restore_extracted_name(extracted_dict, mapping)
    restored["raw_transcript"] = transcript
    restored["language"] = language
    return restored


# ---------------------------------------------------------------------------
# Post-Extraction Plausibility Validation (Applied to both Gemini & Fallback)
# ---------------------------------------------------------------------------

VALID_BENEFICIARY_TYPES = {"pregnant woman", "newborn", "child", "other"}


def validate_and_sanitize_extracted(record: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Validates ranges, types, and physiological plausibility on extracted fields."""
    warnings: list[str] = []

    # Beneficiary name & type
    record["beneficiary_name"] = str(record.get("beneficiary_name") or "").strip()[:200]
    b_type = str(record.get("beneficiary_type") or "other").strip().lower()
    record["beneficiary_type"] = b_type if b_type in VALID_BENEFICIARY_TYPES else "other"

    if record.get("visit_type") is not None:
        vt = str(record["visit_type"]).strip()[:200]
        record["visit_type"] = vt or None

    # Pregnancy months (1..10)
    pm = record.get("pregnancy_months")
    if pm is not None:
        try:
            pm_int = int(pm)
            if 1 <= pm_int <= 10:
                record["pregnancy_months"] = pm_int
            else:
                warnings.append(f"Implausible pregnancy months ({pm}) ignored. Please verify.")
                record["pregnancy_months"] = None
        except (ValueError, TypeError):
            record["pregnancy_months"] = None

    # Blood Pressure plausibility (integers in 50..260 / 30..160, systolic > diastolic)
    sys_val = record.get("bp_systolic")
    dia_val = record.get("bp_diastolic")
    if sys_val is not None or dia_val is not None:
        bp_ok = False
        try:
            if isinstance(sys_val, bool) or isinstance(dia_val, bool):
                raise ValueError("Boolean BP not allowed")
            # Reject non-integer decimals like 120.5
            if (isinstance(sys_val, float) and not sys_val.is_integer()) or (
                isinstance(dia_val, float) and not dia_val.is_integer()
            ):
                warnings.append(
                    f"Decimal blood pressure reading ({sys_val}/{dia_val}) cleared; BP must be whole numbers."
                )
            elif sys_val is None or dia_val is None:
                warnings.append("Incomplete blood pressure reading cleared; enter both systolic and diastolic.")
            else:
                s_int, d_int = int(sys_val), int(dia_val)
                if not (50 <= s_int <= 260 and 30 <= d_int <= 160):
                    warnings.append(
                        f"Implausible blood pressure reading ({s_int}/{d_int} mmHg) cleared. Please verify and enter manually."
                    )
                elif s_int <= d_int:
                    warnings.append(
                        f"Implausible blood pressure reading (systolic {s_int} <= diastolic {d_int}) cleared. Please verify."
                    )
                else:
                    record["bp_systolic"] = s_int
                    record["bp_diastolic"] = d_int
                    bp_ok = True
        except (ValueError, TypeError):
            warnings.append("Invalid blood pressure format cleared. Please verify.")
        if not bp_ok:
            record["bp_systolic"] = None
            record["bp_diastolic"] = None

    # Hemoglobin plausibility (1.5..22.0 g/dL)
    hb = record.get("hemoglobin")
    if hb is not None:
        try:
            if isinstance(hb, bool):
                raise ValueError("Boolean Hb")
            hb_float = float(hb)
            if 1.5 <= hb_float <= 22.0:
                record["hemoglobin"] = round(hb_float, 2)
            else:
                hint = " (did you mean 7.0?)" if hb_float == 70.0 else ""
                warnings.append(
                    f"Implausible hemoglobin value ({hb_float} g/dL{hint}) cleared for manual review."
                )
                record["hemoglobin"] = None
        except (ValueError, TypeError):
            warnings.append("Invalid hemoglobin format cleared.")
            record["hemoglobin"] = None

    # Lists sanitization
    for list_key in ("symptoms", "actions_taken"):
        raw_list = record.get(list_key)
        if not isinstance(raw_list, list):
            record[list_key] = []
        else:
            record[list_key] = [str(x).strip()[:300] for x in raw_list if str(x).strip()]

    # Next visit date validation
    nvd = record.get("next_visit_date")
    if nvd is not None:
        nvd_str = str(nvd).strip()
        if not nvd_str:
            record["next_visit_date"] = None
        else:
            try:
                parsed = date.fromisoformat(nvd_str)
                today_local = get_app_now().date()
                if parsed < today_local - timedelta(days=365) or parsed > today_local + timedelta(days=730):
                    warnings.append(f"Extracted follow-up date ({nvd_str}) out of range and cleared.")
                    record["next_visit_date"] = None
                else:
                    record["next_visit_date"] = nvd_str
            except ValueError:
                record["next_visit_date"] = None

    return record, warnings


# ---------------------------------------------------------------------------
# Unified Extraction Pipeline
# ---------------------------------------------------------------------------

def extract_visit_data(transcript: str, language: str = "hi-IN") -> dict[str, Any]:
    """Orchestrates extraction, privacy handling, plausibility validation, and danger checklist."""
    engine_used = "basic_rule_parser"
    extracted_record = None
    fallback_notice: str | None = None

    if settings.has_gemini_key:
        try:
            logger.info("Attempting extraction with Google Gemini (model=%s)...", settings.gemini_model)
            extracted_record = parse_with_gemini(transcript, language)
            engine_used = "gemini"
        except Exception as e:
            logger.warning("Gemini extraction failed (%s). Falling back to rule-based parser.", _redact_secrets(str(e)))
            extracted_record = None
            fallback_notice = "Gemini unavailable or timed out; used offline rule-based parser instead."

    if extracted_record is None:
        extracted_record = parse_rule_based(transcript, language)
        engine_used = "basic_rule_parser"

    extracted_record, plausibility_warnings = validate_and_sanitize_extracted(extracted_record)

    # Always run deterministic danger-sign checklist on the validated fields & transcript
    danger_details = evaluate_danger_signs_detailed(extracted_record)
    danger_flags = [d["flag"] for d in danger_details]
    danger_reasons = [d["reason"] for d in danger_details]

    extracted_record["danger_flags"] = danger_flags
    extracted_record["danger_reasons"] = danger_reasons

    return {
        "extracted": extracted_record,
        "danger_flags": danger_flags,
        "danger_reasons": danger_reasons,
        "danger_details": danger_details,
        "plausibility_warnings": plausibility_warnings,
        "engine": engine_used,
        "deidentified": engine_used == "gemini",
        "fallback_notice": fallback_notice,
        "disclaimer": "Illustrative checklist, must be validated by a clinician before any real use. This tool does not diagnose.",
    }
