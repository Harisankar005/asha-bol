"""Deterministic Danger-Sign Rules Engine for ASHA Bol.

IMPORTANT CLINICAL DISCLAIMER:
Illustrative checklist, must be validated by a clinician before any real use.
This tool does not diagnose. It provides deterministic triage flags to prompt
standard national frontline referral protocols.
"""

from typing import Dict, Any, List, Tuple

# Clearly labelled clinical thresholds for demonstration
BP_SYSTOLIC_DANGER_THRESHOLD = 140   # mmHg (≥140 indicates hypertension)
BP_DIASTOLIC_DANGER_THRESHOLD = 90   # mmHg (≥90 indicates hypertension)
VERY_LOW_HEMOGLOBIN_THRESHOLD = 7.0  # g/dL (<7.0 g/dL indicates severe anemia per WHO/MoHFW)
HIGH_FEVER_TEMP_F_THRESHOLD = 100.4  # Fahrenheit (≥100.4°F or text indication of high fever)

CLINICAL_DISCLAIMER = (
    "Illustrative checklist, must be validated by a clinician before any real use. "
    "This tool does not diagnose."
)

class DangerSignRule:
    """Represents a deterministic danger-sign evaluation rule."""
    def __init__(self, rule_id: str, name: str, reason: str):
        self.rule_id = rule_id
        self.name = name
        self.reason = reason

    def evaluate(self, data: Dict[str, Any]) -> bool:
        raise NotImplementedError


class HighBloodPressureRule(DangerSignRule):
    """Rule 1: Blood pressure at or above 140/90 mmHg.
    
    Triggers if systolic >= 140 OR diastolic >= 90.
    Boundary verification:
      - 118/76: False (normal vitals)
      - 139/89: False (just below threshold)
      - 140/90: True (at threshold)
      - 130/90: True (diastolic at threshold)
      - 150/100: True (severe hypertension)
    """
    def __init__(self):
        super().__init__(
            rule_id="RULE_HIGH_BP",
            name="Hypertensive Crisis / Pre-eclampsia Risk",
            reason=(
                f"Blood pressure at or above threshold ({BP_SYSTOLIC_DANGER_THRESHOLD}/{BP_DIASTOLIC_DANGER_THRESHOLD} mmHg). "
                "Significant risk of gestational hypertension, pre-eclampsia, or cardiovascular crisis. "
                "Immediate medical officer review required."
            )
        )

    def evaluate(self, data: Dict[str, Any]) -> bool:
        systolic = data.get("bp_systolic")
        diastolic = data.get("bp_diastolic")

        if systolic is not None and systolic >= BP_SYSTOLIC_DANGER_THRESHOLD:
            return True
        if diastolic is not None and diastolic >= BP_DIASTOLIC_DANGER_THRESHOLD:
            return True
        return False


class SevereBleedingRule(DangerSignRule):
    """Rule 2A: Heavy vaginal bleeding / hemorrhage."""
    def __init__(self):
        super().__init__(
            rule_id="RULE_HEAVY_BLEEDING",
            name="Heavy Bleeding / Hemorrhage",
            reason=(
                "Reported heavy vaginal bleeding or severe hemorrhage. "
                "Life-threatening obstetric emergency requiring immediate hospital transfer."
            )
        )

    def evaluate(self, data: Dict[str, Any]) -> bool:
        text = self._combine_text(data).lower()
        keywords = [
            "heavy bleeding", "bleeding", "hemorrhage", "rakthasravam", 
            "raktham pokku", "raththa pokku", "khoon behna", "bahut khoon"
        ]
        return any(kw in text for kw in keywords)

    def _combine_text(self, data: Dict[str, Any]) -> str:
        symptoms = " ".join(data.get("symptoms") or [])
        raw = data.get("raw_transcript") or ""
        return f"{symptoms} {raw}"


class NeurologicalDangerRule(DangerSignRule):
    """Rule 2B: Convulsions or fits, severe headache with blurred vision."""
    def __init__(self):
        super().__init__(
            rule_id="RULE_NEUROLOGICAL_ECLAMPSIA",
            name="Convulsions, Fits, or Severe Headache with Blurred Vision",
            reason=(
                "Reported convulsions/fits or severe headache accompanied by visual disturbances. "
                "Imminent signs of eclampsia or cerebral involvement requiring immediate emergency referral."
            )
        )

    def evaluate(self, data: Dict[str, Any]) -> bool:
        text = self._combine_text(data).lower()
        
        # Convulsions / fits check
        convulsion_kw = ["convulsion", "convulsions", "fit", "fits", "seizure", "daura", "valivu", "kaaka valippu"]
        if any(kw in text for kw in convulsion_kw):
            return True

        # Severe headache + blurred vision combination
        headache_kw = ["headache", "sar dard", "sar mein dard", "thala vedhana", "thalai vali"]
        vision_kw = ["blurred vision", "dhundhla", "dristi kuraivu", "kazhcha kuraivu", "dim vision", "blur"]
        
        has_headache = any(kw in text for kw in headache_kw)
        has_vision = any(kw in text for kw in vision_kw)

        return has_headache and has_vision

    def _combine_text(self, data: Dict[str, Any]) -> str:
        symptoms = " ".join(data.get("symptoms") or [])
        raw = data.get("raw_transcript") or ""
        return f"{symptoms} {raw}"


class ReducedFetalMovementRule(DangerSignRule):
    """Rule 3: Reduced or no fetal movement."""
    def __init__(self):
        super().__init__(
            rule_id="RULE_REDUCED_FETAL_MOVEMENT",
            name="Reduced or Absent Fetal Movement",
            reason=(
                "Reported reduced, absent, or sluggish fetal movement. "
                "Possible acute fetal distress requiring urgent ultrasound / fetal heart sound assessment."
            )
        )

    def evaluate(self, data: Dict[str, Any]) -> bool:
        text = self._combine_text(data).lower()
        keywords = [
            "reduced fetal movement", "no fetal movement", "reduced movement", 
            "no movement", "baby not moving", "bacha hil nahi raha", "hilchal kam",
            "ilakkamilla", "asavu illai", "movement kam"
        ]
        return any(kw in text for kw in keywords)

    def _combine_text(self, data: Dict[str, Any]) -> str:
        symptoms = " ".join(data.get("symptoms") or [])
        raw = data.get("raw_transcript") or ""
        return f"{symptoms} {raw}"


class HighFeverRule(DangerSignRule):
    """Rule 4: High fever in pregnant mother, newborn, or infant."""
    def __init__(self):
        super().__init__(
            rule_id="RULE_HIGH_FEVER",
            name="High Fever / Suspected Infection or Sepsis",
            reason=(
                f"Reported high fever (≥{HIGH_FEVER_TEMP_F_THRESHOLD}°F or severe febrile symptoms). "
                "Risk of maternal sepsis, neonatal sepsis, or acute infection requiring immediate clinical intervention."
            )
        )

    def evaluate(self, data: Dict[str, Any]) -> bool:
        text = self._combine_text(data).lower()
        
        # Check numerical fever in symptoms or text (e.g. 101, 102, 103, 104 F)
        import re
        temp_match = re.search(r'(\d{2,3}(?:\.\d)?)\s*(?:degrees?|deg|°|f|fahrenheit)?', text)
        if temp_match:
            try:
                temp_val = float(temp_match.group(1))
                if 99.5 <= temp_val <= 108.0:
                    if temp_val >= HIGH_FEVER_TEMP_F_THRESHOLD:
                        return True
            except ValueError:
                pass

        keywords = [
            "high fever", "tez bukhar", "kaduvaana kaichal", "koodiya pani",
            "severe fever", "fever 101", "fever 102", "fever 103", "fever 104"
        ]
        if any(kw in text for kw in keywords):
            return True

        # Newborn / infant with any fever is high risk
        beneficiary_type = (data.get("beneficiary_type") or "").lower()
        if beneficiary_type in ["newborn", "child"] and ("fever" in text or "bukhar" in text or "kaichal" in text or "pani" in text):
            return True

        return False

    def _combine_text(self, data: Dict[str, Any]) -> str:
        symptoms = " ".join(data.get("symptoms") or [])
        raw = data.get("raw_transcript") or ""
        return f"{symptoms} {raw}"


class VeryLowHemoglobinRule(DangerSignRule):
    """Rule 5: Very low hemoglobin (Severe Anemia).
    
    Threshold: < 7.0 g/dL.
    """
    def __init__(self):
        super().__init__(
            rule_id="RULE_VERY_LOW_HEMOGLOBIN",
            name="Severe Anemia (Critical Hemoglobin Deficit)",
            reason=(
                f"Hemoglobin is below critical threshold (<{VERY_LOW_HEMOGLOBIN_THRESHOLD} g/dL). "
                "Severe anemia associated with maternal cardiac failure, shock, and fetal compromise. "
                "Urgent medical referral for parenteral iron or blood transfusion assessment."
            )
        )

    def evaluate(self, data: Dict[str, Any]) -> bool:
        hb = data.get("hemoglobin")
        if hb is not None:
            try:
                hb_val = float(hb)
                return hb_val < VERY_LOW_HEMOGLOBIN_THRESHOLD
            except (ValueError, TypeError):
                pass
        
        # Also check text for severe anemia statements
        text = self._combine_text(data).lower()
        keywords = ["severe anemia", "bahut kam hemoglobin", "khoon ki atyadhik kami", "hb 6", "hb 5", "hb 4"]
        return any(kw in text for kw in keywords)

    def _combine_text(self, data: Dict[str, Any]) -> str:
        symptoms = " ".join(data.get("symptoms") or [])
        raw = data.get("raw_transcript") or ""
        return f"{symptoms} {raw}"


# Registry of all deterministic danger rules
DANGER_RULES: List[DangerSignRule] = [
    HighBloodPressureRule(),
    SevereBleedingRule(),
    NeurologicalDangerRule(),
    ReducedFetalMovementRule(),
    HighFeverRule(),
    VeryLowHemoglobinRule(),
]

def evaluate_danger_signs(record: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Evaluates the record against all deterministic danger rules.
    
    Returns:
        (danger_flags, danger_reasons): lists of triggered rule names and explanations.
    """
    flags: List[str] = []
    reasons: List[str] = []

    for rule in DANGER_RULES:
        if rule.evaluate(record):
            flags.append(rule.name)
            reasons.append(rule.reason)

    return flags, reasons
