"""Privacy & De-identification Module for ASHA Bol.

De-identifies transcripts before sending to external LLM providers (e.g. Gemini),
replacing personal identifiers (names, phone numbers) with synthetic placeholders,
and restores the verified fields locally after extraction.
"""

import re
from typing import Tuple, Dict, Any, Optional

# Regex for Indian phone numbers (10 digits starting with 6, 7, 8, or 9, optional +91 / 0 prefix)
PHONE_REGEX = re.compile(r'(?:\+?91[\s-]?)?[6-9]\d{9}')

# Common prefixes and title patterns across Hindi (Devanagari), Malayalam, Tamil, English
NAME_PATTERNS = [
    # "Newborn child Priya has" / "Baby of Anita" / "കുട്ടി പ്രിയ" / "குழந்தை கவிதா"
    r'(?:(?:newborn|child|baby|infant|shishu|kutti|kuzhandhai|കുട്ടി|குழந்தை|शिशु|बच्चा)\s+)+([A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]+)',
    # Name at beginning: "Sunita, 8 months" / "सुनीता, 8 महीने" / "സുനിത, 8 മാസം" / "கவிதா, 8 மாதம்"
    r'^([A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]+)(?:,|\s+is|\s+has|\s+\d|\s+का|\s+की|\s+ude|\s+ku|\s+te)',
    # "Radha ka BP" or "राधा का बीपी" or "അനിതയുടെ ബിപി" or "கவிதாவின் ரத்த அழுத்தம்"
    r'([A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]+)\s+(?:ka|ki|ko|ke|has|have|ude|te|yin|का|की|യുടെ|வின்)\s+(?:bp|blood pressure|checkup|visit|fever|garbham|बीपी|രക്തസമ്മർദ്ദം|ரத்த\s*அழுத்தம்)',
    # "Name: Sunita" or "नाम: सुनीता" or "പേര്: അനിത" or "பெயர்: கவிதா"
    r'(?:name|beneficiary|naam|peru|peyar|नाम|പേര്|பெயர்)\s*(?:is|hai|aayi|:|-)?\s*([A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]+)',
]

def deidentify_transcript(text: str) -> Tuple[str, Dict[str, Any]]:
    """Replaces potential beneficiary names and phone numbers with placeholders.
    
    Returns:
        (deidentified_text, mapping_dict)
    """
    if not text:
        return "", {"original_name": None, "has_pii": False}

    deidentified = text
    detected_name = None
    has_pii = False

    # 1. Replace phone numbers
    phone_matches = PHONE_REGEX.findall(deidentified)
    if phone_matches:
        has_pii = True
        deidentified = PHONE_REGEX.sub("[PHONE_NUMBER]", deidentified)

    # 2. Extract potential beneficiary name candidate
    for pat in NAME_PATTERNS:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            candidate = match.group(1).strip()
            # Filter out non-name words (numbers, vitals words, months)
            if candidate.lower() not in [
                "bp", "blood", "month", "months", "visit", "today", "yesterday", 
                "fever", "sugar", "pregnant", "child", "newborn", "sar", "sar mein",
                "normal", "high", "low", "anc", "pnc"
            ] and not candidate.isdigit():
                detected_name = candidate
                has_pii = True
                break

    # If detected name is found, replace all exact occurrences
    if detected_name:
        escaped = re.escape(detected_name)
        # Indic-safe boundary matching (supports Roman, Devanagari, Malayalam, Tamil characters)
        deidentified = re.sub(
            rf'(?<![A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF]){escaped}(?![A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF])',
            '[BENEFICIARY_NAME]',
            deidentified,
            flags=re.IGNORECASE
        )

    return deidentified, {
        "original_name": detected_name,
        "has_pii": has_pii,
        "deidentified_text": deidentified
    }

def restore_extracted_name(extracted_record: Dict[str, Any], mapping: Dict[str, Any]) -> Dict[str, Any]:
    """Restores the original beneficiary name into the extracted record."""
    original_name = mapping.get("original_name")
    current_name = (extracted_record.get("beneficiary_name") or "").strip()

    # If the model returned the placeholder or empty, but we had detected a valid name, restore it
    if current_name in ["[BENEFICIARY_NAME]", "BENEFICIARY_NAME", ""]:
        if original_name:
            extracted_record["beneficiary_name"] = original_name
    elif "[BENEFICIARY_NAME]" in current_name:
        extracted_record["beneficiary_name"] = current_name.replace("[BENEFICIARY_NAME]", original_name or "").strip()

    return extracted_record
