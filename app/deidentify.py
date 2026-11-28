"""Privacy & De-identification Module for ASHA Bol (Best-Effort).

De-identifies transcripts before sending to external LLM providers (e.g. Gemini),
replacing detected personal identifiers (names, phone numbers) with synthetic placeholders,
and restores the verified name locally after extraction.
"""

import re
from typing import Any

# Regex for Indian phone numbers (supports spaces/hyphens inside 10 digits and +91 prefix)
PHONE_REGEX = re.compile(r"(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}")

_NON_NAME_WORDS = {
    "bp", "blood", "pressure", "month", "months", "visit", "today", "yesterday",
    "fever", "sugar", "pregnant", "child", "newborn", "sar", "sar mein",
    "normal", "high", "low", "anc", "pnc", "baby", "infant", "doctor", "asha",
    "mother", "patient", "beneficiary", "routine", "checkup", "iron", "calcium",
    "tablets", "tablet", "syrup", "paracetamol", "aaj", "maine", "kal", "no", "none",
    "आज", "मैंने", "मैं", "हम", "कल", "गर्भवती", "बीपी", "बुखार",
    "ഇന്ന്", "ഞാൻ", "ഗർഭിണി", "പനി", "ഇன்று", "நான்", "கர்ப்பிணி", "காய்ச்சல்",
}

_CHAR = r"A-Za-z\u0900-\u097F\u0D00-\u0D7F\u0B80-\u0BFF"

NAME_PATTERNS = [
    # "Newborn child Priya has" / "ഗർഭിണി അനിത" / "பயனாளி கவிதா"
    rf"(?:(?:newborn|child|baby|infant|patient|mother|beneficiary|visited|met|saw|shishu|kutti|kuzhandhai|കുട്ടി|ഗർഭിണി|குழந்தை|பயனாளி|किया|शिशु|बच्चा|गर्भवती)\s+)+([{_CHAR}]+(?:\s+[A-Z][a-z]+)?)",
    # Name at beginning: "Sunita Sharma, 8 months" / "सुनीता, 8 महीने" / "സുനിത, 8 മാസം" / "கவிதா, 8 மாதம்"
    rf"^([{_CHAR}]+(?:\s+[A-Z][a-z]+)?)(?:,|\s+is\b|\s+has\b|\s+\d|\s+(?:ka|ki|ko|ke|ude|ku|te|का|की)\b)",
    # "Radha ka BP" / "राधा का बीपी" / "അനിതയുടെ ബിപി" / "கவிதாவின் ரத்த அழுத்தம்"
    rf"([{_CHAR}]+(?:\s+[A-Z][a-z]+)?)\s+(?:ka|ki|ko|ke|has|have|ude|te|yin|का|की|से|യുടെ|வின்)\s+(?:bp|blood\s+pressure|checkup|visit|fever|garbham|मुलाकात|बीपी|രക്തസമ്മർദ്ദം|ரத்த\s*அழுத்தம்)",
    # "Name: Sunita" / "नाम: सुनीता" / "പേര്: അനിത" / "பெயர்: கவிதா"
    rf"(?:name|beneficiary|naam|peru|peyar|नाम|പേര്|பெயர்)\s*(?:is|hai|aayi|:|-)?\s*([{_CHAR}]+(?:\s+[A-Z][a-z]+)?)",
    # Middle-of-sentence Capitalized name before comma + age/months/BP: e.g. "Today visited Meera Nair, 6 months"
    r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?)\s*,\s*(?:\d+\s*(?:months?|years?)|bp|fever|pregnant)",
]


def deidentify_transcript(text: str) -> tuple[str, dict[str, Any]]:
    """Replaces potential beneficiary names and phone numbers with placeholders (best-effort)."""
    if not text:
        return "", {"original_name": None, "has_pii": False}

    deidentified = text
    detected_name = None
    has_pii = False

    if PHONE_REGEX.search(deidentified):
        has_pii = True
        deidentified = PHONE_REGEX.sub("[PHONE_NUMBER]", deidentified)

    for pat in NAME_PATTERNS:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            candidate = match.group(1).strip()
            words = [w.lower() for w in candidate.split()]
            if (
                candidate
                and not any(w in _NON_NAME_WORDS for w in words)
                and not candidate.isdigit()
            ):
                detected_name = candidate
                has_pii = True
                break

    if detected_name:
        escaped = re.escape(detected_name)
        deidentified = re.sub(
            rf"(?<![{_CHAR}]){escaped}(?![{_CHAR}])",
            "[BENEFICIARY_NAME]",
            deidentified,
            flags=re.IGNORECASE,
        )

    return deidentified, {
        "original_name": detected_name,
        "has_pii": has_pii,
        "deidentified_text": deidentified,
    }


def restore_extracted_name(extracted_record: dict[str, Any], mapping: dict[str, Any]) -> dict[str, Any]:
    """Restores the original beneficiary name into the extracted record."""
    original_name = mapping.get("original_name")
    current_name = (extracted_record.get("beneficiary_name") or "").strip()

    if current_name in ("[BENEFICIARY_NAME]", "BENEFICIARY_NAME", ""):
        if original_name:
            extracted_record["beneficiary_name"] = original_name
    elif "[BENEFICIARY_NAME]" in current_name:
        extracted_record["beneficiary_name"] = current_name.replace(
            "[BENEFICIARY_NAME]", original_name or ""
        ).strip()

    return extracted_record
