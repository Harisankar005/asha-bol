"""Unit tests for extraction service and multilingual fallback parser."""
import pytest
from app.extractor import parse_rule_based, extract_visit_data

def test_utterance_1_normal_anc_english():
    """Utterance 1: Sunita, 8 months pregnant, BP 130 by 90, iron tablets given, next visit in two weeks."""
    text = "Sunita, 8 months pregnant, BP 130 by 90, iron tablets given, next visit in two weeks"
    result = extract_visit_data(text, "en-IN")
    extracted = result["extracted"]

    assert extracted["beneficiary_name"] == "Sunita"
    assert extracted["beneficiary_type"] == "pregnant woman"
    assert extracted["pregnancy_months"] == 8
    assert extracted["bp_systolic"] == 130
    assert extracted["bp_diastolic"] == 90
    assert any("iron" in a.lower() for a in extracted["actions_taken"])
    assert extracted["next_visit_date"] is not None
    assert len(result["danger_flags"]) == 0  # No danger flags for 130/90 systolic < 140 and diastolic <= 90 (wait: diastolic is 90!)

def test_utterance_2_high_bp_danger_sign_hindi():
    """Utterance 2: Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai (Must flag)."""
    text = "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai"
    result = extract_visit_data(text, "hi-IN")
    extracted = result["extracted"]

    assert extracted["beneficiary_name"] == "Radha"
    assert extracted["bp_systolic"] == 150
    assert extracted["bp_diastolic"] == 100
    assert len(extracted["symptoms"]) >= 1
    
    # Check that danger flags are detected
    assert len(result["danger_flags"]) >= 2
    assert any("Hypertensive" in f for f in result["danger_flags"])
    assert any("Convulsions, Fits" in f for f in result["danger_flags"])
    assert len(result["danger_reasons"]) >= 2

def test_utterance_3_newborn_with_fever():
    """Utterance 3: Newborn child Priya has fever 102 degrees, breast feeding well, paracetamol syrup advised."""
    text = "Newborn child Priya has fever 102 degrees, breast feeding well, paracetamol syrup advised"
    result = extract_visit_data(text, "en-IN")
    extracted = result["extracted"]

    assert extracted["beneficiary_name"] == "Priya"
    assert extracted["beneficiary_type"] == "newborn"
    assert any("fever" in s.lower() for s in extracted["symptoms"])
    assert any("paracetamol" in a.lower() for a in extracted["actions_taken"])
    
    # Must flag high fever in newborn
    assert len(result["danger_flags"]) >= 1
    assert any("Fever" in f for f in result["danger_flags"])

def test_utterance_4_missing_name_never_guessed():
    """Utterance 4: Note with missing name must show an empty field, not a guess."""
    text = "BP 120 by 80, 5 months pregnant, calcium tablets provided"
    result = extract_visit_data(text, "en-IN")
    extracted = result["extracted"]

    # Beneficiary name MUST be empty string, never a guess or random word
    assert extracted["beneficiary_name"] == ""
    assert extracted["beneficiary_type"] == "pregnant woman"
    assert extracted["pregnancy_months"] == 5
    assert extracted["bp_systolic"] == 120
    assert extracted["bp_diastolic"] == 80
    assert any("calcium" in a.lower() for a in extracted["actions_taken"])
    assert len(result["danger_flags"]) == 0

def test_malayalam_and_tamil_parsing():
    """Verify parsing handles Malayalam and Tamil terms."""
    # Malayalam note: Sunitha, 7 maasam garbham, rakthasravam undu (heavy bleeding)
    ml_text = "Sunitha, 7 maasam garbham, rakthasravam undu, hospital referral advised"
    ml_result = extract_visit_data(ml_text, "ml-IN")
    assert ml_result["extracted"]["beneficiary_name"] == "Sunitha"
    assert ml_result["extracted"]["beneficiary_type"] == "pregnant woman"
    assert any("Bleeding" in f for f in ml_result["danger_flags"])

    # Tamil note: Kavitha, karppam, BP 145/95
    ta_text = "Kavitha, karppam, BP 145/95, mathirai koduthom"
    ta_result = extract_visit_data(ta_text, "ta-IN")
    assert ta_result["extracted"]["beneficiary_name"] == "Kavitha"
    assert ta_result["extracted"]["bp_systolic"] == 145
    assert any("Hypertensive" in f for f in ta_result["danger_flags"])
