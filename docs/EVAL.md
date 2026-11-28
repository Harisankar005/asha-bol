# ASHA Bol Fallback Parser & Danger-Rules Evaluation

Evaluated **40** labelled synthetic utterances across English, Hindi, Malayalam, and Tamil using the **offline rule-based parser** (`parse_rule_based`) plus deterministic danger checklist (`evaluate_danger_signs_detailed`).

## Field Extraction Accuracy (Offline Rule-Based Fallback)

| Field | Correct | Total | Accuracy |
| :--- | :---: | :---: | :---: |
| `beneficiary_name` | 35 | 40 | 87.5% |
| `beneficiary_type` | 31 | 34 | 91.2% |
| `pregnancy_months` | 28 | 31 | 90.3% |
| `bp_systolic` | 29 | 31 | 93.5% |
| `bp_diastolic` | 29 | 31 | 93.5% |
| `hemoglobin` | 6 | 6 | 100.0% |

## Deterministic Danger-Flag Precision & Recall

| Metric | Value |
| :--- | :--- |
| True Positives (TP) | 23 |
| False Positives (FP) | 1 |
| False Negatives (FN) | 2 |
| True Negatives (TN) | 14 |
| **Precision** | **95.8%** |
| **Recall** | **92.0%** |

## Known Misses & Honest Limitations

- `EN-07` (False Positive Danger): `Lakshmi, 7 months pregnant, no bleeding, no headache, fetal movement is normal, BP 118/76` -> flagged ['Heavy Vaginal Bleeding Reported']
- `EN-10` (False Negative Danger): `Sunita, 6 months pregnant, BP one forty by ninety` (Spoken number words (known miss in rule parser))
- `EN-10` field `bp_systolic`: expected `140`, got `None` (Spoken number words (known miss in rule parser))
- `EN-10` field `bp_diastolic`: expected `90`, got `None` (Spoken number words (known miss in rule parser))
- `HI-03` field `beneficiary_name`: expected `Radha`, got `` (Hindi negation)
- `HI-05` field `beneficiary_name`: expected `Suman`, got `` (Name with 'ko' before non-vital word (known miss))
- `HI-06` field `beneficiary_name`: expected `सुनीता`, got `` (Devanagari script + digits (known miss on महीने/गर्भवती))
- `HI-06` field `beneficiary_type`: expected `pregnant woman`, got `other` (Devanagari script + digits (known miss on महीने/गर्भवती))
- `HI-06` field `pregnancy_months`: expected `8`, got `None` (Devanagari script + digits (known miss on महीने/गर्भवती))
- `HI-09` (False Negative Danger): `Radha ka BP ek sau chalis by nabbe hai` (Spoken Hindi numbers (known miss))
- `HI-09` field `bp_systolic`: expected `140`, got `None` (Spoken Hindi numbers (known miss))
- `HI-09` field `bp_diastolic`: expected `90`, got `None` (Spoken Hindi numbers (known miss))
- `ML-10` field `beneficiary_name`: expected `സുനിത`, got `` (Malayalam script (known miss on മാസം/ഗർഭം))
- `ML-10` field `beneficiary_type`: expected `pregnant woman`, got `other` (Malayalam script (known miss on മാസം/ഗർഭം))
- `ML-10` field `pregnancy_months`: expected `7`, got `None` (Malayalam script (known miss on മാസം/ഗർഭം))
- `TA-10` field `beneficiary_name`: expected `கவிதா`, got `` (Tamil script (known miss on மாதம்/கர்ப்பம்))
- `TA-10` field `beneficiary_type`: expected `pregnant woman`, got `other` (Tamil script (known miss on மாதம்/கர்ப்பம்))
- `TA-10` field `pregnancy_months`: expected `6`, got `None` (Tamil script (known miss on மாதம்/கர்ப்பம்))

### Key Takeaways
- Spoken number words (e.g., `'one forty by ninety'`, `'ek sau chalis'`) are intentionally not guessed by the fallback parser and rely on Gemini or manual worker entry.
- Native Indic script pregnancy terms (e.g., `मास/महीने गर्भवती`, `മാസം ഗർഭം`, `மாதம் கர்ப்பம்`) are not yet matched by the fallback regexes and are counted honestly as misses above.
- When `GEMINI_API_KEY` is configured, structured LLM extraction handles spoken numbers and native Indic phrasing while the deterministic checklist still computes all danger flags.
