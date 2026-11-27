"""Unit tests for deterministic danger-signs rules engine.

Tests all clinical observation rules, non-diagnostic phrasings, and boundary conditions.
"""
import pytest
from app.danger_rules import (
    HighBloodPressureRule,
    SevereBleedingRule,
    NeurologicalDangerRule,
    ReducedFetalMovementRule,
    HighFeverRule,
    VeryLowHemoglobinRule,
    evaluate_danger_signs,
    BP_SYSTOLIC_DANGER_THRESHOLD,
    BP_DIASTOLIC_DANGER_THRESHOLD,
    VERY_LOW_HEMOGLOBIN_THRESHOLD,
    HIGH_FEVER_TEMP_F_THRESHOLD,
    CLINICAL_DISCLAIMER,
)

def test_high_blood_pressure_boundary():
    """Rule 1: Blood pressure threshold tests (boundary cases: 139/89 vs 140/90, 118/76, 130/90)."""
    rule = HighBloodPressureRule()

    # Normal baseline: 118/76 mmHg -> no flag
    assert rule.evaluate({"bp_systolic": 118, "bp_diastolic": 76}) is False

    # Just below boundary: 139/89 mmHg -> no flag
    assert rule.evaluate({"bp_systolic": 139, "bp_diastolic": 89}) is False

    # Diastolic at threshold: 130/90 mmHg -> flags!
    assert rule.evaluate({"bp_systolic": 130, "bp_diastolic": 90}) is True

    # Systolic boundary hit: 140/85 mmHg -> flags!
    assert rule.evaluate({"bp_systolic": 140, "bp_diastolic": 85}) is True

    # Both at threshold: 140/90 mmHg -> flags!
    assert rule.evaluate({"bp_systolic": 140, "bp_diastolic": 90}) is True

    # Severe hypertension: 150/100 mmHg -> flags!
    assert rule.evaluate({"bp_systolic": 150, "bp_diastolic": 100}) is True

    # Missing vitals
    assert rule.evaluate({"bp_systolic": None, "bp_diastolic": None}) is False

    # Non-diagnostic observation + referral action check
    assert "Blood pressure is at or above illustrative threshold" in rule.reason
    assert "Refer to ANM or Primary Health Centre" in rule.reason
    assert "140/90" in rule.reason
    # Ensure no diagnostic labels
    assert "pre-eclampsia" not in rule.reason.lower()
    assert "hypertensive crisis" not in rule.reason.lower()


def test_severe_bleeding_rule():
    """Rule 2A: Heavy vaginal bleeding detection across multilingual terms."""
    rule = SevereBleedingRule()

    assert rule.evaluate({"raw_transcript": "Patient reports heavy bleeding since morning"}) is True
    assert rule.evaluate({"raw_transcript": "rakthasravam undu"}) is True  # Malayalam
    assert rule.evaluate({"raw_transcript": "bahut khoon beh raha hai"}) is True  # Hindi
    assert rule.evaluate({"raw_transcript": "raththa pokku irukku"}) is True  # Tamil
    assert rule.evaluate({"raw_transcript": "Mild back pain, taking rest"}) is False
    assert "nearest equipped healthcare facility" in rule.reason.lower()
    assert "hemorrhage" not in rule.name.lower()


def test_neurological_danger_rule():
    """Rule 2B: Convulsions, fits, and severe headache with blurred vision."""
    rule = NeurologicalDangerRule()

    # Fits / convulsions
    assert rule.evaluate({"raw_transcript": "Mother had fits and loss of consciousness"}) is True
    assert rule.evaluate({"raw_transcript": "daura pad gaya tha"}) is True  # Hindi fits

    # Severe headache AND blurred vision combination
    assert rule.evaluate({
        "raw_transcript": "sar mein dard aur dhundhla dikh raha hai",
        "symptoms": ["headache", "blurred vision"]
    }) is True

    # Isolated mild headache WITHOUT vision disturbance -> should NOT trigger flag
    assert rule.evaluate({
        "raw_transcript": "mild sar dard after long walk",
        "symptoms": ["mild headache"]
    }) is False
    assert "Prompt clinical referral to Medical Officer" in rule.reason
    assert "eclampsia" not in rule.reason.lower()


def test_reduced_fetal_movement_rule():
    """Rule 3: Reduced or absent fetal movement."""
    rule = ReducedFetalMovementRule()

    assert rule.evaluate({"raw_transcript": "Reduced fetal movement for last 24 hours"}) is True
    assert rule.evaluate({"raw_transcript": "bacha hil nahi raha hai"}) is True
    assert rule.evaluate({"raw_transcript": "ilakkamilla"}) is True  # Malayalam
    assert rule.evaluate({"raw_transcript": "asavu illai"}) is True  # Tamil
    assert rule.evaluate({"raw_transcript": "baby is kicking actively"}) is False
    assert "Clinical evaluation by ANM or Medical Officer" in rule.reason


def test_high_fever_rule():
    """Rule 4: High fever evaluation and newborn vulnerability."""
    rule = HighFeverRule()

    # Numerical boundary test
    assert rule.evaluate({"raw_transcript": "Temperature is 102 degrees Fahrenheit"}) is True
    assert rule.evaluate({"raw_transcript": "Fever is 100.4 F"}) is True  # Boundary
    assert rule.evaluate({"raw_transcript": "Temperature is 98.6 normal"}) is False

    # Newborn with any fever
    assert rule.evaluate({
        "beneficiary_type": "newborn",
        "raw_transcript": "baby has fever",
        "symptoms": ["fever"]
    }) is True

    # Adult with mild normal temperature
    assert rule.evaluate({
        "beneficiary_type": "pregnant woman",
        "raw_transcript": "routine ANC checkup, temperature 98.4"
    }) is False
    assert "sepsis" not in rule.reason.lower()


def test_very_low_hemoglobin_rule():
    """Rule 5: Very low hemoglobin boundary (< 7.0 g/dL)."""
    rule = VeryLowHemoglobinRule()

    # Boundary: 6.9 g/dL is critical (< 7.0)
    assert rule.evaluate({"hemoglobin": 6.9}) is True

    # Boundary: 7.0 g/dL is not below threshold (< 7.0)
    assert rule.evaluate({"hemoglobin": 7.0}) is False

    # Normal: 11.5 g/dL
    assert rule.evaluate({"hemoglobin": 11.5}) is False

    # Text indication
    assert rule.evaluate({"raw_transcript": "Severe anemia noted, hb 6.2"}) is True
    assert "Below 7.0 g/dL Threshold" in rule.name
    assert "Refer to Medical Officer for clinical management" in rule.reason


def test_evaluate_danger_signs_composite():
    """Test composite evaluator and disclaimer check."""
    # Test record with multiple danger signs: high BP and severe headache with blurred vision
    record = {
        "bp_systolic": 150,
        "bp_diastolic": 100,
        "raw_transcript": "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai",
        "symptoms": ["sar mein dard", "dhundhla dikh raha hai"]
    }
    flags, reasons = evaluate_danger_signs(record)
    assert len(flags) >= 2
    assert any("Blood Pressure At or Above" in f for f in flags)
    assert any("Convulsions, Fits" in f for f in flags)
    assert len(reasons) == len(flags)

    # Mandatory disclaimer constant check
    assert "must be validated by a clinician" in CLINICAL_DISCLAIMER
    assert "does not diagnose" in CLINICAL_DISCLAIMER
