"""Comprehensive Section C tests: Danger-rule negation, boundary precision, units, non-diagnosis, and review triggers."""
import pytest
from starlette.testclient import TestClient

from app.danger_rules import (
    DANGER_RULES,
    evaluate_danger_signs,
    evaluate_danger_signs_detailed,
)
from app.main import app

client = TestClient(app)


# C1: Multilingual negations must NOT flag
@pytest.mark.parametrize(
    "transcript",
    [
        "Sunita has no bleeding and BP 118/76",
        "Patient reports no fits today",
        "No headache and vision is clear",
        "Fetal movement is normal and active",
        "Radha ko khoon nahi aa raha hai, BP 118/76",
        "Patient ko bukhar nahi hai",
        "രക്തസ്രാവം ഇല്ല, ബിപി 118/76",
        "പനി ഇല്ല, സാധാരണ പരിശോധന",
        "இரத்தப்போக்கு இல்லை, ரத்த அழுத்தம் 118/76",
        "காய்ச்சல் இல்லை, வலிப்பு இல்லை",
    ],
)
def test_c1_negations_do_not_flag(transcript):
    flags, reasons = evaluate_danger_signs({"raw_transcript": transcript, "beneficiary_type": "pregnant woman"})
    assert flags == [], f"Unexpected flag {flags} for negated input: {transcript}"
    assert reasons == []


@pytest.mark.parametrize(
    "transcript",
    [
        "Mother reports no fetal movement since morning",
        "കുട്ടി അനങ്ങുന്നില്ല",
        "குழந்தை அசைவு இல்லை",
    ],
)
def test_c1_absent_fetal_movement_still_flags(transcript):
    flags, _ = evaluate_danger_signs({"raw_transcript": transcript, "beneficiary_type": "pregnant woman"})
    assert any("Fetal Movement" in f for f in flags)


def test_c1_mixed_clause_negation_and_positive():
    flags, _ = evaluate_danger_signs(
        {
            "raw_transcript": "No bleeding, but severe headache and blurred vision",
            "beneficiary_type": "pregnant woman",
        }
    )
    assert len(flags) == 1
    assert "Convulsions, Fits" in flags[0]


# C2: Exact boundary precision
@pytest.mark.parametrize(
    "record,should_flag",
    [
        ({"bp_systolic": 139, "bp_diastolic": 89}, False),
        ({"bp_systolic": 140, "bp_diastolic": 89}, True),
        ({"bp_systolic": 139, "bp_diastolic": 90}, True),
        ({"bp_systolic": 140, "bp_diastolic": 90}, True),
        ({"hemoglobin": 7.0}, False),
        ({"hemoglobin": 6.9}, True),
        ({"raw_transcript": "Temperature 100.3 F", "beneficiary_type": "pregnant woman"}, False),
        ({"raw_transcript": "Temperature 100.4 F", "beneficiary_type": "pregnant woman"}, True),
    ],
)
def test_c2_exact_boundary_values(record, should_flag):
    flags, _ = evaluate_danger_signs(record)
    assert bool(flags) is should_flag


# C3: Celsius conversion & ambiguous numbers never guessed
def test_c3_celsius_and_ambiguous_numbers():
    # 38.0 C == 100.4 F -> flags
    f1, _ = evaluate_danger_signs({"raw_transcript": "Mother temp 38.0 C", "beneficiary_type": "pregnant woman"})
    assert any("High Fever" in f for f in f1)

    # 37.9 C == 100.22 F -> below threshold -> no flag
    f2, _ = evaluate_danger_signs({"raw_transcript": "Mother temp 37.9 C", "beneficiary_type": "pregnant woman"})
    assert f2 == []

    # Ambiguous numbers like 102 in BP or 38 in weeks must NOT trigger fever
    f3, _ = evaluate_danger_signs({"raw_transcript": "Sunita 38 weeks pregnant, BP 102/70, house 101"})
    assert f3 == []


# C4: Newborn vs adult below-threshold fever
def test_c4_newborn_vs_adult_fever():
    nb_flags, _ = evaluate_danger_signs({"beneficiary_type": "newborn", "raw_transcript": "baby has mild fever 99.5 F"})
    assert any("High Fever" in f for f in nb_flags)

    adult_flags, _ = evaluate_danger_signs(
        {"beneficiary_type": "pregnant woman", "raw_transcript": "temperature 99.5 F"}
    )
    assert adult_flags == []


# C5: Multiple simultaneous flags ordered consistently, no duplicates
def test_c5_multiple_flags_ordered_no_duplicates():
    rec = {
        "bp_systolic": 150,
        "bp_diastolic": 100,
        "hemoglobin": 6.2,
        "raw_transcript": "heavy bleeding, severe headache and blurred vision, no fetal movement, fever 102 F",
        "beneficiary_type": "pregnant woman",
    }
    flags1, _ = evaluate_danger_signs(rec)
    flags2, _ = evaluate_danger_signs(rec)
    assert len(flags1) == 6
    assert len(flags1) == len(set(flags1))
    assert flags1 == flags2


# C6: Missing vitals produce no flag and no crash
def test_c6_missing_vitals_safe():
    flags, reasons = evaluate_danger_signs({})
    assert flags == []
    assert reasons == []


# C7: Every rule name and reason is strictly non-diagnostic
def test_c7_no_diagnostic_words_in_any_rule():
    banned_words = [
        "preeclampsia",
        "pre-eclampsia",
        "eclampsia",
        "sepsis",
        "hemorrhage",
        "hypertensive crisis",
        "shock",
    ]
    for rule in DANGER_RULES:
        combined = f"{rule.name} {rule.reason}".lower()
        for word in banned_words:
            assert word not in combined, f"Diagnostic word '{word}' found in {rule.rule_id}"


# C8: Determinism
def test_c8_deterministic_repeated_runs():
    rec = {"bp_systolic": 145, "bp_diastolic": 95, "raw_transcript": "sar mein dard aur dhundhla"}
    results = [evaluate_danger_signs_detailed(rec) for _ in range(5)]
    assert all(r == results[0] for r in results)


# C9: Review aid exact trigger exposed in /api/extract
def test_c9_review_aid_trigger_details_in_api():
    res = client.post(
        "/api/extract",
        json={"transcript": "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai"},
    )
    assert res.status_code == 200
    details = res.json()["danger_details"]
    assert len(details) == 2
    triggers = " ".join(d["trigger"] for d in details)
    assert "BP 150/100 mmHg" in triggers
    assert "blurred vision" in triggers.lower()
