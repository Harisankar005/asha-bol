"""Extraction service for ASHA Bol.

Provides dual-engine extraction:
1. Google Gemini via google-genai SDK with JSON schema (when GEMINI_API_KEY is configured).
   Includes pre-flight de-identification of PII (names, phone numbers) and local restoration.
2. Robust deterministic rule-based parser handling English, Hindi, Malayalam, Tamil
   (native and romanised scripts) as a fallback when no key is set or upon API failure.
"""

import re
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Tuple, Optional, List
from app.config import settings, get_app_now
from app.deidentify import deidentify_transcript, restore_extracted_name
from app.danger_rules import evaluate_danger_signs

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

def parse_rule_based(transcript: str, language: str = "hi-IN") -> Dict[str, Any]:
    """Deterministic extractor for Hindi, Malayalam, Tamil, and English mixes.
    
    Adheres strictly to the rule: Missing fields stay empty. Never guess.
    """
    text = (transcript or "").strip()
    lower_text = text.lower()

    # 1. Beneficiary Type & Pregnancy Months
    beneficiary_type = "other"
    pregnancy_months: Optional[int] = None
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

    # 2. Blood Pressure (e.g. "BP 130 by 90", "150/100", "BP 120 80", "140 by 90")
    bp_systolic: Optional[int] = None
    bp_diastolic: Optional[int] = None

    bp_patterns = [
        r'(?:bp|blood\s*pressure)?\s*(\d{2,3})\s*(?:/|by|over|\s+)\s*(\d{2,3})',
        r'(\d{2,3})\s*/\s*(\d{2,3})',
    ]
    for pat in bp_patterns:
        bp_match = re.search(pat, lower_text)
        if bp_match:
            try:
                sys_cand = int(bp_match.group(1))
                dia_cand = int(bp_match.group(2))
                # Validate reasonable physiological range
                if 70 <= sys_cand <= 260 and 40 <= dia_cand <= 160:
                    bp_systolic = sys_cand
                    bp_diastolic = dia_cand
                    break
            except ValueError:
                pass

    # 3. Hemoglobin (e.g. "Hb 10.5", "hemoglobin 6.8", "hb is 11")
    hemoglobin: Optional[float] = None
    hb_match = re.search(r'(?:hb|hemoglobin|haemoglobin|blood count)\s*(?:is|hai|aayi|:|=)?\s*(\d{1,2}(?:\.\d{1,2})?)', lower_text)
    if hb_match:
        try:
            hb_cand = float(hb_match.group(1))
            if 2.0 <= hb_cand <= 20.0:
                hemoglobin = hb_cand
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

    # 5. Symptoms Extraction
    symptoms: List[str] = []
    symptom_triggers = [
        ("sar mein dard aur dhundhla dikh raha hai", ["Severe headache (sar mein dard)", "Blurred vision (dhundhla dikh raha hai)"]),
        ("sar mein dard", ["Headache (sar mein dard)"]),
        ("sar dard", ["Headache"]),
        ("dhundhla", ["Blurred vision"]),
        ("fever 102", ["High fever (102°F)"]),
        ("fever 101", ["Fever (101°F)"]),
        ("fever", ["Fever"]),
        ("bukhar", ["Fever (bukhar)"]),
        ("pani", ["Fever"]),
        ("kaichal", ["Fever"]),
        ("bleeding", ["Vaginal bleeding"]),
        ("rakthasravam", ["Bleeding"]),
        ("convulsions", ["Convulsions / Fits"]),
        ("fits", ["Convulsions / Fits"]),
        ("daura", ["Fits"]),
        ("reduced movement", ["Reduced fetal movement"]),
        ("no movement", ["Absent fetal movement"]),
        ("swelling", ["Pedal edema / swelling"]),
        ("soojan", ["Swelling (soojan)"])
    ]
    for trigger, symp_list in symptom_triggers:
        if trigger in lower_text:
            for s in symp_list:
                if s not in symptoms:
                    symptoms.append(s)

    # 6. Actions Taken
    actions_taken: List[str] = []
    action_triggers = [
        ("iron tablets given", "Iron & Folic Acid (IFA) tablets distributed"),
        ("iron tablets", "Iron tablets given"),
        ("ifa tablets", "IFA tablets distributed"),
        ("calcium tablets", "Calcium supplements provided"),
        ("calcium", "Calcium tablets provided"),
        ("paracetamol syrup advised", "Paracetamol syrup advised"),
        ("paracetamol", "Paracetamol given/advised"),
        ("breast feeding well", "Breastfeeding monitored and encouraged"),
        ("breast feeding", "Breastfeeding counselled"),
        ("referred to phc", "Referred to Primary Health Centre (PHC)"),
        ("referred", "Referral initiated"),
        ("hospital", "Advised hospital visit"),
        ("diet", "Nutritional diet counselling provided"),
        ("rest", "Adequate bed rest advised")
    ]
    for trigger, act_text in action_triggers:
        if trigger in lower_text:
            if act_text not in actions_taken:
                actions_taken.append(act_text)

    # 7. Next Visit Date (computed in APP_TIMEZONE)
    next_visit_date: Optional[str] = None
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

def parse_with_gemini(transcript: str, language: str = "hi-IN") -> Dict[str, Any]:
    """Calls Gemini API using google-genai with JSON schema and de-identification."""
    from google import genai
    from google.genai import types

    # Step A: De-identify text before sending externally
    deidentified_text, mapping = deidentify_transcript(transcript)

    client = genai.Client(api_key=settings.gemini_api_key)

    prompt = (
        "You are an expert medical scribe for Indian frontline health workers (ASHA/Anganwadi). "
        "Extract structured health visit data from the following spoken note. "
        "Strict rules: "
        "1. Never guess any name or vital signs. If not mentioned or uncertain, leave as empty string or null. "
        "2. If the text mentions [BENEFICIARY_NAME], keep '[BENEFICIARY_NAME]' as beneficiary_name. "
        "3. Interpret Hindi, Malayalam, Tamil, or Indian English terms accurately.\n\n"
        f"Spoken Note: \"{deidentified_text}\""
    )

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=GEMINI_VISIT_SCHEMA,
            temperature=0.1,
        )
    )

    extracted_dict = json.loads(response.text)

    # Step B: Restore original name locally
    restored = restore_extracted_name(extracted_dict, mapping)
    restored["raw_transcript"] = transcript
    restored["language"] = language
    return restored


# ---------------------------------------------------------------------------
# Unified Extraction Pipeline
# ---------------------------------------------------------------------------

def extract_visit_data(transcript: str, language: str = "hi-IN") -> Dict[str, Any]:
    """Orchestrates extraction, privacy handling, and deterministic danger checklist.
    
    Returns:
        {
            "extracted": VisitRecordDict,
            "danger_flags": List[str],
            "danger_reasons": List[str],
            "engine": "gemini" | "basic_rule_parser",
            "deidentified": bool
        }
    """
    engine_used = "basic_rule_parser"
    extracted_record = None

    if settings.has_gemini_key:
        try:
            logger.info("Attempting extraction with Google Gemini...")
            extracted_record = parse_with_gemini(transcript, language)
            engine_used = "gemini"
        except Exception as e:
            logger.warning("Gemini extraction failed (%s). Falling back to rule-based parser.", e)
            extracted_record = None

    if extracted_record is None:
        extracted_record = parse_rule_based(transcript, language)
        engine_used = "basic_rule_parser"

    # Always run deterministic danger-sign checklist on the extracted data
    danger_flags, danger_reasons = evaluate_danger_signs(extracted_record)

    extracted_record["danger_flags"] = danger_flags
    extracted_record["danger_reasons"] = danger_reasons

    return {
        "extracted": extracted_record,
        "danger_flags": danger_flags,
        "danger_reasons": danger_reasons,
        "engine": engine_used,
        "deidentified": settings.has_gemini_key,
        "disclaimer": "Illustrative checklist, must be validated by a clinician before any real use. This tool does not diagnose."
    }
