"""Deterministic Danger-Sign Rules Engine for ASHA Bol.

IMPORTANT CLINICAL DISCLAIMER:
Illustrative checklist, must be validated by a clinician before any real use.
This tool does not diagnose. It provides deterministic triage flags based on
frontline observations to prompt standard national referral actions.
"""

import re
from typing import Any

# Clearly labelled clinical thresholds for demonstration
BP_SYSTOLIC_DANGER_THRESHOLD = 140   # mmHg (>=140 triggers)
BP_DIASTOLIC_DANGER_THRESHOLD = 90   # mmHg (>=90 triggers)
VERY_LOW_HEMOGLOBIN_THRESHOLD = 7.0  # g/dL (<7.0 g/dL triggers)
HIGH_FEVER_TEMP_F_THRESHOLD = 100.4  # Fahrenheit (>=100.4 F / 38.0 C triggers)

CLINICAL_DISCLAIMER = (
    "Illustrative checklist, must be validated by a clinician before any real use. "
    "This tool does not diagnose."
)

# Contrast or sentence delimiters break negation scope cleanly (ignore decimals like 38.0 or 100.4)
_SEGMENT_SPLIT_RE = re.compile(
    r"(?<!\d)\.(?!\d)|[;\n!?]+|\b(?:but|however|although|except|while|"
    r"lekin|par|magar|phir\s+bhi|pakshe|ennal|aanaal)\b|लेकिन|पर|मगर|പക്ഷേ|എന്നാൽ|ஆனால்",
    re.IGNORECASE,
)

# List separators within a segment allow shared negation ("no A or B", "A, B, C kuch nahi")
_LIST_SPLIT_RE = re.compile(
    r",|\b(?:or|and|nor|ya|aur|va|evam|athava|allenkil|um|allathu)\b|"
    r"या|और|അല്ലെങ്കിൽ|അഥവാ|அல்லது|மற்றும்",
    re.IGNORECASE,
)

_PRE_NEGATIONS = (
    r"\b(?:no|not|without|denied|denies|absent|negative\s+for|none|never|neither|nor|free\s+of|"
    r"nahi|nahin|na|bina|illa|illatha|illai)\b"
    r"|नहीं|बिना|ഇല്ല|ഇല്ലാത്ത|இல்லை|இல்லாத"
)
_POST_NEGATIONS = (
    r"\b(?:nahi|nahin|nahi\s+hai|kuch\s+nahi|kuch\s+bhi\s+nahi|nahi\s+aa\s+raha|nahi\s+ho\s+raha|"
    r"not\s+present|absent|none|nil|normal|is\s+normal|resolved|stopped|theek\s+hai|"
    r"illa|onnum\s+illa|illai|ethuvum\s+illai|ondrum\s+illai|normal\s+aanu)\b"
    r"|कुछ\s*नहीं|कोई\s*नहीं|नहीं\s*है|नहीं|ठीक\s*है|"
    r"ഒന്നുമില്ല|ഒന്നും\s*ഇല്ല|എതുമില്ല|ഇല്ല|ഇല്ലായിരുന്നു|സാധാരണമാണ്|"
    r"எதுவும்\s*இல்லை|ஒன்றும்\s*இல்லை|இல்லை|சாதாரணமாக"
)
_LIST_POST_NEGATIONS = (
    r"\b(?:kuch\s+nahi|kuch\s+bhi\s+nahi|nahi\s+hai|nahi|nahin|"
    r"onnum\s+illa|illa|ethuvum\s+illai|ondrum\s+illai|illai|none|absent|not\s+present)\b"
    r"|कुछ\s*नहीं|कोई\s*नहीं|नहीं\s*है|नहीं|"
    r"ഒന്നുമില്ല|ഒന്നും\s*ഇല്ല|എതുമില്ല|ഇല്ല|"
    r"எதுவும்\s*இல்லை|ஒன்றும்\s*இல்லை|இல்லை"
)
_POSITIVE_BREAK_RE = re.compile(
    r"\b(?:is|was|are|were|has|have|had|present|presents|reported|reports|complains|noted|"
    r"started|developed|hai|aa\s+raha|ho\s+raha|tha|thi|und|undu|ullathu|aanu|irukku)\b|"
    r"है|आ\s*रहा|हो\s*रहा|ഉണ്ട്|ആണ്|உள்ளது|இருக்கு|\d",
    re.IGNORECASE,
)

_PRE_NEG_RE = re.compile(_PRE_NEGATIONS, re.IGNORECASE)
_POST_NEG_RE = re.compile(_POST_NEGATIONS, re.IGNORECASE)
_LIST_POST_NEG_RE = re.compile(_LIST_POST_NEGATIONS, re.IGNORECASE)


def _has_unnegated_positive_assertion(clause: str) -> bool:
    """Returns True if a sub-clause contains a positive verb/number assertion."""
    if not _POSITIVE_BREAK_RE.search(clause):
        return False
    cleaned = re.sub(r"\bnahi\s+hai\b|नहीं\s*है", "", clause, flags=re.IGNORECASE)
    return bool(_POSITIVE_BREAK_RE.search(cleaned))


def _is_list_negated(clauses: list[str], idx: int) -> bool:
    """Checks whether clause[idx] falls under an ancestor pre-negation or trailing SOV post-negation."""
    current = clauses[idx]
    for prev_idx in range(idx - 1, max(-1, idx - 6), -1):
        prev = clauses[prev_idx]
        if _PRE_NEG_RE.search(prev) and not _has_unnegated_positive_assertion(prev):
            if all(not _has_unnegated_positive_assertion(clauses[k]) for k in range(prev_idx + 1, idx + 1)):
                return True
        if _has_unnegated_positive_assertion(prev):
            break

    if not _has_unnegated_positive_assertion(current):
        for next_idx in range(idx + 1, min(len(clauses), idx + 6)):
            nxt = clauses[next_idx]
            if _LIST_POST_NEG_RE.search(nxt) and not _PRE_NEG_RE.match(nxt.strip()):
                return True
            if _has_unnegated_positive_assertion(nxt) or _PRE_NEG_RE.match(nxt.strip()):
                break

    return False



def _find_non_negated_match(text: str, keywords: list[str]) -> str | None:
    """Finds the first keyword occurrence in text not negated locally or in a list."""
    if not text:
        return None
    segments = _SEGMENT_SPLIT_RE.split(text)
    for raw_segment in segments:
        segment = raw_segment.strip()
        if not segment:
            continue
        clauses = [c.strip() for c in _LIST_SPLIT_RE.split(segment) if c.strip()]
        for idx, clause in enumerate(clauses):
            clause_lower = clause.lower()
            for kw in keywords:
                if kw.isascii():
                    pat = re.compile(rf"\b{re.escape(kw.lower())}\b")
                    m = pat.search(clause_lower)
                    if not m:
                        continue
                    start, end = m.start(), m.end()
                    matched_text = clause[start:end]
                else:
                    idx_kw = clause_lower.find(kw.lower())
                    if idx_kw == -1:
                        continue
                    start, end = idx_kw, idx_kw + len(kw)
                    matched_text = clause[start:end]

                before = clause_lower[max(0, start - 35):start]
                after = clause_lower[end:min(len(clause_lower), end + 35)]
                if _PRE_NEG_RE.search(before) or _POST_NEG_RE.search(after):
                    continue
                if _is_list_negated(clauses, idx):
                    continue
                return matched_text.strip()
    return None


def _combine_text(data: dict[str, Any]) -> str:
    symptoms = " , ".join(data.get("symptoms") or [])
    raw = data.get("raw_transcript") or ""
    if symptoms and raw:
        return f"{symptoms} , {raw}"
    return symptoms or raw


class DangerSignRule:
    """Represents a deterministic danger-sign evaluation rule."""

    def __init__(self, rule_id: str, name: str, reason: str):
        self.rule_id = rule_id
        self.name = name
        self.reason = reason

    def evaluate_trigger(self, data: dict[str, Any]) -> str | None:
        """Returns the exact observed value/phrase that triggered the rule, or None."""
        raise NotImplementedError

    def evaluate(self, data: dict[str, Any]) -> bool:
        return self.evaluate_trigger(data) is not None


class HighBloodPressureRule(DangerSignRule):
    """Rule 1: Blood pressure at or above 140/90 mmHg."""

    def __init__(self):
        super().__init__(
            rule_id="RULE_HIGH_BP",
            name="Blood Pressure At or Above 140/90 Threshold",
            reason=(
                f"Blood pressure is at or above illustrative threshold ({BP_SYSTOLIC_DANGER_THRESHOLD}/{BP_DIASTOLIC_DANGER_THRESHOLD} mmHg). "
                "Refer to ANM or Primary Health Centre (PHC) for clinical assessment."
            ),
        )

    def evaluate_trigger(self, data: dict[str, Any]) -> str | None:
        systolic = data.get("bp_systolic")
        diastolic = data.get("bp_diastolic")

        sys_high = systolic is not None and systolic >= BP_SYSTOLIC_DANGER_THRESHOLD
        dia_high = diastolic is not None and diastolic >= BP_DIASTOLIC_DANGER_THRESHOLD
        if sys_high or dia_high:
            sys_disp = systolic if systolic is not None else "?"
            dia_disp = diastolic if diastolic is not None else "?"
            return f"BP {sys_disp}/{dia_disp} mmHg"
        return None


class SevereBleedingRule(DangerSignRule):
    """Rule 2A: Heavy vaginal bleeding reported."""

    def __init__(self):
        super().__init__(
            rule_id="RULE_HEAVY_BLEEDING",
            name="Heavy Vaginal Bleeding Reported",
            reason=(
                "Reported heavy vaginal bleeding. "
                "Prompt transfer to nearest equipped healthcare facility recommended."
            ),
        )

    def evaluate_trigger(self, data: dict[str, Any]) -> str | None:
        text = _combine_text(data)
        keywords = [
            "heavy bleeding",
            "vaginal bleeding",
            "bleeding",
            "rakthasravam",
            "raktham pokku",
            "raththa pokku",
            "khoon behna",
            "khoon aa raha",
            "bahut khoon",
            "रक्तस्राव",
            "खून",
            "രക്തസ്രാവം",
            "ഇരട്ടപ്പോക്ക്",
            "இரத்தப்போக்கு",
        ]
        match = _find_non_negated_match(text, keywords)
        return f'Phrase: "{match}"' if match else None


class NeurologicalDangerRule(DangerSignRule):
    """Rule 2B: Convulsions, fits, or severe headache with blurred vision."""

    def __init__(self):
        super().__init__(
            rule_id="RULE_NEUROLOGICAL_SIGNS",
            name="Convulsions, Fits, or Severe Headache with Blurred Vision",
            reason=(
                "Reported convulsions/fits or severe headache accompanied by blurred vision. "
                "Prompt clinical referral to Medical Officer advised."
            ),
        )

    def evaluate_trigger(self, data: dict[str, Any]) -> str | None:
        text = _combine_text(data)

        convulsion_kw = [
            "convulsion",
            "convulsions",
            "fit",
            "fits",
            "seizure",
            "daura",
            "valivu",
            "kaaka valippu",
            "दौरा",
            "അപസ്മാരം",
            "വലിപ്പ്",
            "வலிப்பு",
        ]
        conv_match = _find_non_negated_match(text, convulsion_kw)
        if conv_match:
            return f'Phrase: "{conv_match}"'

        headache_kw = [
            "severe headache",
            "headache",
            "sar dard",
            "sar mein dard",
            "thala vedhana",
            "thalai vali",
            "सिर दर्द",
            "തലവേദന",
            "தலைவலி",
        ]
        vision_kw = [
            "blurred vision",
            "dhundhla",
            "dhundhla dikh raha hai",
            "dristi kuraivu",
            "kazhcha kuraivu",
            "dim vision",
            "blur",
            "धुंधला",
            "കാഴ്ച മങ്ങൽ",
            "பார்வை மங்கல்",
        ]

        head_match = _find_non_negated_match(text, headache_kw)
        vision_match = _find_non_negated_match(text, vision_kw)
        if head_match and vision_match:
            return f'Phrases: "{head_match}" + "{vision_match}"'
        return None


class ReducedFetalMovementRule(DangerSignRule):
    """Rule 3: Reduced or absent fetal movement reported."""

    def __init__(self):
        super().__init__(
            rule_id="RULE_REDUCED_FETAL_MOVEMENT",
            name="Reduced or Absent Fetal Movement Reported",
            reason=(
                "Reported reduced or absent fetal movement. "
                "Clinical evaluation by ANM or Medical Officer recommended."
            ),
        )

    def evaluate_trigger(self, data: dict[str, Any]) -> str | None:
        text = _combine_text(data)
        lower = text.lower()
        # Explicitly ignore reassuring statements
        if any(ok in lower for ok in ("fetal movement is normal", "normal fetal movement", "kicking actively", "movement is normal")):
            return None

        # Notice: "no fetal movement" IS a positive danger trigger, so do not run generic negation on these phrases.
        danger_phrases = [
            "reduced fetal movement",
            "no fetal movement",
            "absent fetal movement",
            "reduced movement",
            "no movement",
            "baby not moving",
            "bacha hil nahi raha",
            "hilchal kam",
            "ilakkamilla",
            "asavu illai",
            "movement kam",
            "बच्चा हिल नहीं रहा",
            "കുട്ടി അനങ്ങുന്നില്ല",
            "ചലനം കുറവ്",
            "குழந்தை அசைவு இல்லை",
        ]
        for phrase in danger_phrases:
            if phrase in lower:
                return f'Phrase: "{phrase}"'
        return None


class HighFeverRule(DangerSignRule):
    """Rule 4: High fever (>=100.4 F / 38.0 C) or fever in newborn/child."""

    def __init__(self):
        super().__init__(
            rule_id="RULE_HIGH_FEVER",
            name="High Fever / Acute Temperature Elevation",
            reason=(
                f"Observed elevated temperature (>= {HIGH_FEVER_TEMP_F_THRESHOLD} F / 38.0 C, or fever in newborn/child). "
                "Prompt clinical evaluation by Medical Officer recommended."
            ),
        )

    def _extract_temperature_f(self, text: str) -> tuple[float, str] | None:
        """Extracts temperature in Fahrenheit only when temperature/unit context is unambiguous."""
        lower = text.lower()

        # 1. Explicit Celsius pattern: e.g. 38.0 C, 38°C, 38 celsius
        c_match = re.search(
            r"\b(\d{2}(?:\.\d{1,2})?)\s*(?:°\s*c|deg(?:rees?)?\s*c|celsius|centigrade|c\b)",
            lower,
        )
        if c_match:
            try:
                c_val = float(c_match.group(1))
                if 34.0 <= c_val <= 44.0:
                    f_val = round((c_val * 9.0 / 5.0) + 32.0, 2)
                    return f_val, f"{c_val} C ({f_val} F)"
            except ValueError:
                pass

        # 2. Explicit Fahrenheit or degree pattern: e.g. 100.4 F, 102 degrees, 101°
        f_match = re.search(
            r"\b(\d{2,3}(?:\.\d{1,2})?)\s*(?:°\s*f|deg(?:rees?)?\s*f|fahrenheit|degrees?|deg|°|f\b)",
            lower,
        )
        if f_match:
            try:
                f_val = float(f_match.group(1))
                if 94.0 <= f_val <= 108.0:
                    return f_val, f"{f_val} F"
            except ValueError:
                pass

        # 3. Fever word directly followed by numeric reading: e.g. "fever 102", "temp 100.4", "bukhar 101"
        ctx_match = re.search(
            r"(?:fever|temp|temperature|bukhar|kaichal|pani)\s*(?:is|hai|:|=)?\s*(\d{2,3}(?:\.\d{1,2})?)\b(?!\s*(?:/|weeks?|months?|kg|tablets?|mg))",
            lower,
        )
        if ctx_match:
            try:
                val = float(ctx_match.group(1))
                if 34.0 <= val <= 44.0:
                    f_val = round((val * 9.0 / 5.0) + 32.0, 2)
                    return f_val, f"{val} C ({f_val} F)"
                if 94.0 <= val <= 108.0:
                    return val, f"{val} F"
            except ValueError:
                pass

        return None

    def evaluate_trigger(self, data: dict[str, Any]) -> str | None:
        text = _combine_text(data)
        beneficiary_type = (data.get("beneficiary_type") or "").lower()

        temp_info = self._extract_temperature_f(text)
        if temp_info is not None:
            temp_f, disp = temp_info
            if temp_f >= HIGH_FEVER_TEMP_F_THRESHOLD:
                return f"Temperature {disp}"
            # Temperature explicitly measured and below threshold -> only flag if newborn/child with fever keywords
            if beneficiary_type not in ("newborn", "child"):
                return None

        # High fever phrases (always trigger if non-negated)
        high_fever_kw = [
            "high fever",
            "tez bukhar",
            "kaduvaana kaichal",
            "koodiya pani",
            "severe fever",
            "तेज बुखार",
            "കടുത്ത പനി",
            "கடும் காய்ச்சல்",
        ]
        hf_match = _find_non_negated_match(text, high_fever_kw)
        if hf_match:
            return f'Phrase: "{hf_match}"'

        # Newborn / child with any non-negated fever symptom
        if beneficiary_type in ("newborn", "child"):
            nb_fever_kw = ["fever", "bukhar", "kaichal", "pani", "बुखार", "പനി", "காய்ச்சல்"]
            nb_match = _find_non_negated_match(text, nb_fever_kw)
            if nb_match:
                return f'Newborn/child fever: "{nb_match}"'

        return None


class VeryLowHemoglobinRule(DangerSignRule):
    """Rule 5: Hemoglobin below 7.0 g/dL threshold."""

    def __init__(self):
        super().__init__(
            rule_id="RULE_VERY_LOW_HEMOGLOBIN",
            name="Hemoglobin Below 7.0 g/dL Threshold",
            reason=(
                f"Hemoglobin is below illustrative threshold (<{VERY_LOW_HEMOGLOBIN_THRESHOLD} g/dL). "
                "Refer to Medical Officer for clinical management."
            ),
        )

    def evaluate_trigger(self, data: dict[str, Any]) -> str | None:
        hb = data.get("hemoglobin")
        if hb is not None:
            try:
                hb_val = float(hb)
                if hb_val < VERY_LOW_HEMOGLOBIN_THRESHOLD:
                    return f"Hemoglobin {hb_val} g/dL"
                return None
            except (ValueError, TypeError):
                pass

        text = _combine_text(data)
        kw = [
            "very low hemoglobin",
            "bahut kam hemoglobin",
            "khoon ki atyadhik kami",
            "hb 6",
            "hb 5",
            "hb 4",
        ]
        match = _find_non_negated_match(text, kw)
        return f'Phrase: "{match}"' if match else None


DANGER_RULES: list[DangerSignRule] = [
    HighBloodPressureRule(),
    SevereBleedingRule(),
    NeurologicalDangerRule(),
    ReducedFetalMovementRule(),
    HighFeverRule(),
    VeryLowHemoglobinRule(),
]


def evaluate_danger_signs_detailed(record: dict[str, Any]) -> list[dict[str, str]]:
    """Evaluates all deterministic danger rules and returns ordered, deduplicated details."""
    details: list[dict[str, str]] = []
    seen_ids: set[str] = set()

    for rule in DANGER_RULES:
        if rule.rule_id in seen_ids:
            continue
        trigger = rule.evaluate_trigger(record)
        if trigger is not None:
            seen_ids.add(rule.rule_id)
            details.append(
                {
                    "rule_id": rule.rule_id,
                    "flag": rule.name,
                    "reason": rule.reason,
                    "trigger": trigger,
                }
            )
    return details


def evaluate_danger_signs(record: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Evaluates the record against all deterministic danger rules."""
    details = evaluate_danger_signs_detailed(record)
    return [d["flag"] for d in details], [d["reason"] for d in details]
