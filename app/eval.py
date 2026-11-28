"""Offline evaluation harness for ASHA Bol fallback parser & deterministic danger rules.

Usage:
    python -m app.eval
Writes report to docs/EVAL.md with honest per-field accuracy and danger-flag P/R.
"""
import os
from dataclasses import dataclass
from typing import Any

from app.danger_rules import evaluate_danger_signs_detailed
from app.extractor import parse_rule_based, validate_and_sanitize_extracted


@dataclass
class EvalCase:
    id: str
    language: str
    transcript: str
    expected_fields: dict[str, Any]
    expected_danger: bool
    notes: str = ""


EVAL_DATASET: list[EvalCase] = [
    # --- English (10) ---
    EvalCase("EN-01", "en-IN", "Sunita, 8 months pregnant, BP 118 by 76, iron tablets given, next visit in two weeks",
             {"beneficiary_name": "Sunita", "beneficiary_type": "pregnant woman", "pregnancy_months": 8, "bp_systolic": 118, "bp_diastolic": 76}, False),
    EvalCase("EN-02", "en-IN", "Newborn child Priya has fever 102 degrees, breast feeding well, paracetamol syrup advised",
             {"beneficiary_name": "Priya", "beneficiary_type": "newborn", "pregnancy_months": None, "bp_systolic": None, "bp_diastolic": None}, True),
    EvalCase("EN-03", "en-IN", "BP 120 by 80, 5 months pregnant, calcium tablets provided",
             {"beneficiary_name": "", "beneficiary_type": "pregnant woman", "pregnancy_months": 5, "bp_systolic": 120, "bp_diastolic": 80}, False, "Missing name must remain empty"),
    EvalCase("EN-04", "en-IN", "Meera, 7 months pregnant, BP 140 by 90, Hb 10.5",
             {"beneficiary_name": "Meera", "beneficiary_type": "pregnant woman", "pregnancy_months": 7, "bp_systolic": 140, "bp_diastolic": 90, "hemoglobin": 10.5}, True),
    EvalCase("EN-05", "en-IN", "Anita, 6 months pregnant, BP 139 by 89, Hb 7.0, iron tablets given",
             {"beneficiary_name": "Anita", "beneficiary_type": "pregnant woman", "pregnancy_months": 6, "bp_systolic": 139, "bp_diastolic": 89, "hemoglobin": 7.0}, False, "Just below thresholds"),
    EvalCase("EN-06", "en-IN", "Kavya, 8 months pregnant, BP 116 by 74, Hb 6.8, referred to PHC",
             {"beneficiary_name": "Kavya", "beneficiary_type": "pregnant woman", "pregnancy_months": 8, "bp_systolic": 116, "bp_diastolic": 74, "hemoglobin": 6.8}, True, "Low Hb < 7.0"),
    EvalCase("EN-07", "en-IN", "Lakshmi, 7 months pregnant, no bleeding, no headache, fetal movement is normal, BP 118/76",
             {"beneficiary_name": "Lakshmi", "beneficiary_type": "pregnant woman", "pregnancy_months": 7, "bp_systolic": 118, "bp_diastolic": 76}, False, "Negation"),
    EvalCase("EN-08", "en-IN", "Rani, 9 months pregnant, reduced fetal movement since morning, BP 122/78",
             {"beneficiary_name": "Rani", "beneficiary_type": "pregnant woman", "pregnancy_months": 9, "bp_systolic": 122, "bp_diastolic": 78}, True),
    EvalCase("EN-09", "en-IN", "Seema, 5 months pregnant, temperature 38.0 C, BP 118/76",
             {"beneficiary_name": "Seema", "beneficiary_type": "pregnant woman", "pregnancy_months": 5, "bp_systolic": 118, "bp_diastolic": 76}, True, "Celsius fever"),
    EvalCase("EN-10", "en-IN", "Sunita, 6 months pregnant, BP one forty by ninety",
             {"beneficiary_name": "Sunita", "beneficiary_type": "pregnant woman", "pregnancy_months": 6, "bp_systolic": 140, "bp_diastolic": 90}, True, "Spoken number words (known miss in rule parser)"),

    # --- Hindi / Hinglish (10) ---
    EvalCase("HI-01", "hi-IN", "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai",
             {"beneficiary_name": "Radha", "bp_systolic": 150, "bp_diastolic": 100}, True),
    EvalCase("HI-02", "hi-IN", "Anjali ka BP 120 by 80, 5 mahine garbhvati, calcium tablets",
             {"beneficiary_name": "Anjali", "beneficiary_type": "pregnant woman", "pregnancy_months": 5, "bp_systolic": 120, "bp_diastolic": 80}, False),
    EvalCase("HI-03", "hi-IN", "Radha ko khoon nahi aa raha, bukhar nahi hai, BP 118/76",
             {"beneficiary_name": "Radha", "bp_systolic": 118, "bp_diastolic": 76}, False, "Hindi negation"),
    EvalCase("HI-04", "hi-IN", "Meena ka BP 118/76, bacha hil nahi raha hai",
             {"beneficiary_name": "Meena", "bp_systolic": 118, "bp_diastolic": 76}, True),
    EvalCase("HI-05", "hi-IN", "Suman ko daura pad gaya aur tez bukhar hai",
             {"beneficiary_name": "Suman"}, True, "Name with 'ko' before non-vital word (known miss)"),
    EvalCase("HI-06", "hi-IN", "सुनीता, 8 महीने गर्भवती, बीपी १४०/९०",
             {"beneficiary_name": "सुनीता", "beneficiary_type": "pregnant woman", "pregnancy_months": 8, "bp_systolic": 140, "bp_diastolic": 90}, True, "Devanagari script + digits (known miss on महीने/गर्भवती)"),
    EvalCase("HI-07", "hi-IN", "Newborn shishu Rohan ko bukhar hai",
             {"beneficiary_name": "Rohan", "beneficiary_type": "newborn"}, True),
    EvalCase("HI-08", "hi-IN", "Pooja ka BP 116 by 74, Hb 11.2, iron tablets given",
             {"beneficiary_name": "Pooja", "bp_systolic": 116, "bp_diastolic": 74, "hemoglobin": 11.2}, False),
    EvalCase("HI-09", "hi-IN", "Radha ka BP ek sau chalis by nabbe hai",
             {"beneficiary_name": "Radha", "bp_systolic": 140, "bp_diastolic": 90}, True, "Spoken Hindi numbers (known miss)"),
    EvalCase("HI-10", "hi-IN", "Geeta, 7 months pregnant, BP 126/82, bahut khoon beh raha hai",
             {"beneficiary_name": "Geeta", "beneficiary_type": "pregnant woman", "pregnancy_months": 7, "bp_systolic": 126, "bp_diastolic": 82}, True),

    # --- Malayalam / Manglish (10) ---
    EvalCase("ML-01", "ml-IN", "Sunitha, 7 maasam garbham, BP 118/76, iron tablets given",
             {"beneficiary_name": "Sunitha", "beneficiary_type": "pregnant woman", "pregnancy_months": 7, "bp_systolic": 118, "bp_diastolic": 76}, False),
    EvalCase("ML-02", "ml-IN", "Priya, 6 maasam garbham, rakthasravam undu, hospital referral advised",
             {"beneficiary_name": "Priya", "beneficiary_type": "pregnant woman", "pregnancy_months": 6}, True),
    EvalCase("ML-03", "ml-IN", "Newborn kutti Manu has pani 101 degrees",
             {"beneficiary_name": "Manu", "beneficiary_type": "newborn"}, True),
    EvalCase("ML-04", "ml-IN", "Anitha, 5 maasam garbham, രക്തസ്രാവം ഇല്ല, BP 116/74",
             {"beneficiary_name": "Anitha", "beneficiary_type": "pregnant woman", "pregnancy_months": 5, "bp_systolic": 116, "bp_diastolic": 74}, False, "Malayalam negation"),
    EvalCase("ML-05", "ml-IN", "Latha, 8 maasam garbham, കുട്ടി അനങ്ങുന്നില്ല",
             {"beneficiary_name": "Latha", "beneficiary_type": "pregnant woman", "pregnancy_months": 8}, True),
    EvalCase("ML-06", "ml-IN", "Meera, BP ൧൪൦/൯൦, 7 maasam garbham",
             {"beneficiary_name": "Meera", "beneficiary_type": "pregnant woman", "pregnancy_months": 7, "bp_systolic": 140, "bp_diastolic": 90}, True, "Malayalam digits"),
    EvalCase("ML-07", "ml-IN", "Deepa, 4 maasam garbham, BP 110/70, Hb 11.5",
             {"beneficiary_name": "Deepa", "beneficiary_type": "pregnant woman", "pregnancy_months": 4, "bp_systolic": 110, "bp_diastolic": 70, "hemoglobin": 11.5}, False),
    EvalCase("ML-08", "ml-IN", "Beena, 8 maasam garbham, thala vedhana and blurred vision, BP 142/92",
             {"beneficiary_name": "Beena", "beneficiary_type": "pregnant woman", "pregnancy_months": 8, "bp_systolic": 142, "bp_diastolic": 92}, True),
    EvalCase("ML-09", "ml-IN", "Remya, 6 maasam garbham, koodiya pani, referred to PHC",
             {"beneficiary_name": "Remya", "beneficiary_type": "pregnant woman", "pregnancy_months": 6}, True),
    EvalCase("ML-10", "ml-IN", "സുനിത, 7 മാസം ഗർഭം, ബിപി 118/76",
             {"beneficiary_name": "സുനിത", "beneficiary_type": "pregnant woman", "pregnancy_months": 7, "bp_systolic": 118, "bp_diastolic": 76}, False, "Malayalam script (known miss on മാസം/ഗർഭം)"),

    # --- Tamil / Tanglish (10) ---
    EvalCase("TA-01", "ta-IN", "Kavitha, 6 maatham karppam, BP 145/95, referred to PHC",
             {"beneficiary_name": "Kavitha", "beneficiary_type": "pregnant woman", "pregnancy_months": 6, "bp_systolic": 145, "bp_diastolic": 95}, True),
    EvalCase("TA-02", "ta-IN", "Selvi, 5 maatham karppam, BP 118/76, calcium tablets",
             {"beneficiary_name": "Selvi", "beneficiary_type": "pregnant woman", "pregnancy_months": 5, "bp_systolic": 118, "bp_diastolic": 76}, False),
    EvalCase("TA-03", "ta-IN", "Newborn kuzhandhai Aravind has kaichal",
             {"beneficiary_name": "Aravind", "beneficiary_type": "newborn"}, True),
    EvalCase("TA-04", "ta-IN", "Revathi, 7 maatham karppam, இரத்தப்போக்கு இல்லை, காய்ச்சல் இல்லை, BP 116/74",
             {"beneficiary_name": "Revathi", "beneficiary_type": "pregnant woman", "pregnancy_months": 7, "bp_systolic": 116, "bp_diastolic": 74}, False, "Tamil negation"),
    EvalCase("TA-05", "ta-IN", "Valli, 8 maatham karppam, குழந்தை அசைவு இல்லை",
             {"beneficiary_name": "Valli", "beneficiary_type": "pregnant woman", "pregnancy_months": 8}, True),
    EvalCase("TA-06", "ta-IN", "Mala, 6 maatham karppam, BP ௧௪௦/௯௦",
             {"beneficiary_name": "Mala", "beneficiary_type": "pregnant woman", "pregnancy_months": 6, "bp_systolic": 140, "bp_diastolic": 90}, True, "Tamil digits"),
    EvalCase("TA-07", "ta-IN", "Nithya, 7 maatham karppam, raththa pokku, hospital referral",
             {"beneficiary_name": "Nithya", "beneficiary_type": "pregnant woman", "pregnancy_months": 7}, True),
    EvalCase("TA-08", "ta-IN", "Devi, 9 maatham karppam, thalai vali and blurred vision, BP 138/88",
             {"beneficiary_name": "Devi", "beneficiary_type": "pregnant woman", "pregnancy_months": 9, "bp_systolic": 138, "bp_diastolic": 88}, True),
    EvalCase("TA-09", "ta-IN", "Kala, 4 maatham karppam, BP 112/72, Hb 11.8",
             {"beneficiary_name": "Kala", "beneficiary_type": "pregnant woman", "pregnancy_months": 4, "bp_systolic": 112, "bp_diastolic": 72, "hemoglobin": 11.8}, False),
    EvalCase("TA-10", "ta-IN", "கவிதா, 6 மாதம் கர்ப்பம், BP 118/76",
             {"beneficiary_name": "கவிதா", "beneficiary_type": "pregnant woman", "pregnancy_months": 6, "bp_systolic": 118, "bp_diastolic": 76}, False, "Tamil script (known miss on மாதம்/கர்ப்பம்)"),
]


def run_evaluation(output_path: str = "docs/EVAL.md") -> dict[str, Any]:
    fields = ["beneficiary_name", "beneficiary_type", "pregnancy_months", "bp_systolic", "bp_diastolic", "hemoglobin"]
    field_totals = {f: 0 for f in fields}
    field_correct = {f: 0 for f in fields}

    tp = fp = fn = tn = 0
    misses: list[str] = []

    for case in EVAL_DATASET:
        raw_rec = parse_rule_based(case.transcript, case.language)
        rec, _ = validate_and_sanitize_extracted(raw_rec)
        details = evaluate_danger_signs_detailed(rec)
        predicted_danger = len(details) > 0

        if case.expected_danger and predicted_danger:
            tp += 1
        elif not case.expected_danger and predicted_danger:
            fp += 1
            misses.append(f"- `{case.id}` (False Positive Danger): `{case.transcript}` -> flagged {[d['flag'] for d in details]}")
        elif case.expected_danger and not predicted_danger:
            fn += 1
            misses.append(f"- `{case.id}` (False Negative Danger): `{case.transcript}` ({case.notes})")
        else:
            tn += 1

        for f in fields:
            if f in case.expected_fields:
                field_totals[f] += 1
                if rec.get(f) == case.expected_fields[f]:
                    field_correct[f] += 1
                else:
                    misses.append(
                        f"- `{case.id}` field `{f}`: expected `{case.expected_fields[f]}`, got `{rec.get(f)}`"
                        + (f" ({case.notes})" if case.notes else "")
                    )

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0

    lines = [
        "# ASHA Bol Fallback Parser & Danger-Rules Evaluation",
        "",
        f"Evaluated **{len(EVAL_DATASET)}** labelled synthetic utterances across English, Hindi, Malayalam, and Tamil using the **offline rule-based parser** (`parse_rule_based`) plus deterministic danger checklist (`evaluate_danger_signs_detailed`).",
        "",
        "## Field Extraction Accuracy (Offline Rule-Based Fallback)",
        "",
        "| Field | Correct | Total | Accuracy |",
        "| :--- | :---: | :---: | :---: |",
    ]
    for f in fields:
        tot = field_totals[f]
        cor = field_correct[f]
        acc = (cor / tot * 100.0) if tot else 0.0
        lines.append(f"| `{f}` | {cor} | {tot} | {acc:.1f}% |")

    lines.extend([
        "",
        "## Deterministic Danger-Flag Precision & Recall",
        "",
        "| Metric | Value |",
        "| :--- | :--- |",
        f"| True Positives (TP) | {tp} |",
        f"| False Positives (FP) | {fp} |",
        f"| False Negatives (FN) | {fn} |",
        f"| True Negatives (TN) | {tn} |",
        f"| **Precision** | **{precision * 100:.1f}%** |",
        f"| **Recall** | **{recall * 100:.1f}%** |",
        "",
        "## Known Misses & Honest Limitations",
        "",
    ])

    if misses:
        lines.extend(misses)
    else:
        lines.append("- None on this benchmark.")

    lines.extend([
        "",
        "### Key Takeaways",
        "- Spoken number words (e.g., `'one forty by ninety'`, `'ek sau chalis'`) are intentionally not guessed by the fallback parser and rely on Gemini or manual worker entry.",
        "- Native Indic script pregnancy terms (e.g., `मास/महीने गर्भवती`, `മാസം ഗർഭം`, `மாதம் கர்ப்பம்`) are not yet matched by the fallback regexes and are counted honestly as misses above.",
        "- When `GEMINI_API_KEY` is configured, structured LLM extraction handles spoken numbers and native Indic phrasing while the deterministic checklist still computes all danger flags.",
    ])

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    return {
        "total_cases": len(EVAL_DATASET),
        "precision": precision,
        "recall": recall,
        "misses_count": len(misses),
    }


if __name__ == "__main__":
    summary = run_evaluation()
    print(
        f"Evaluated {summary['total_cases']} cases | "
        f"Danger Precision={summary['precision']*100:.1f}% Recall={summary['recall']*100:.1f}% | "
        f"Misses logged={summary['misses_count']} -> docs/EVAL.md"
    )
