"""Unit tests for extraction service and multilingual fallback parser."""
from app.extractor import extract_visit_data


def test_utterance_1_normal_anc_english():
    """Utterance 1: Sunita, 8 months pregnant, BP 118 by 76, iron tablets given, next visit in two weeks."""
    text = "Sunita, 8 months pregnant, BP 118 by 76, iron tablets given, next visit in two weeks"
    result = extract_visit_data(text, "en-IN")
    extracted = result["extracted"]

    assert extracted["beneficiary_name"] == "Sunita"
    assert extracted["beneficiary_type"] == "pregnant woman"
    assert extracted["pregnancy_months"] == 8
    assert extracted["bp_systolic"] == 118
    assert extracted["bp_diastolic"] == 76
    assert any("iron" in a.lower() for a in extracted["actions_taken"])
    assert extracted["next_visit_date"] is not None
    assert len(result["danger_flags"]) == 0  # Normal vitals: no danger flags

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
    assert any("Blood Pressure At or Above" in f for f in result["danger_flags"])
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
    assert any("Blood Pressure At or Above" in f for f in ta_result["danger_flags"])

def test_gemini_timeout_or_error_falls_back_to_rule_parser():
    """Verify that if Gemini raises an error or times out, fallback parser is used and engine reported."""
    from unittest.mock import patch

    from app.config import settings
    
    original_key = settings.gemini_api_key
    settings.gemini_api_key = "mock_api_key_test"

    text = "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai"

    try:
        # Mock parse_with_gemini to simulate a network timeout
        with patch("app.extractor.parse_with_gemini", side_effect=TimeoutError("Gemini API call timed out after 10s")):
            result = extract_visit_data(text, "hi-IN")
            
            # Must report engine as basic_rule_parser
            assert result["engine"] == "basic_rule_parser"
            # Extracted data must still be correct via fallback
            assert result["extracted"]["beneficiary_name"] == "Radha"
            assert result["extracted"]["bp_systolic"] == 150
            assert result["extracted"]["bp_diastolic"] == 100
            assert len(result["danger_flags"]) >= 2
    finally:
        settings.gemini_api_key = original_key


def test_symptoms_populated_across_languages_and_respects_negation():
    """Symptoms populate matched phrases across all 4 languages while respecting negation."""
    r1 = extract_visit_data("Radha, BP 150 by 100, severe headache and blurred vision", "en-IN")
    assert r1["extracted"]["symptoms"] == ["Severe headache", "Blurred vision"]
    assert any("Convulsions, Fits" in f for f in r1["danger_flags"])

    r2 = extract_visit_data(
        "Meera, 7 months pregnant, BP 118 by 76, no bleeding, no headache, no fever",
        "en-IN",
    )
    assert r2["extracted"]["symptoms"] == []
    assert r2["danger_flags"] == []

    # Hindi, Malayalam, and Tamil script symptom extraction
    hi = extract_visit_data("लता, तेज सिर दर्द और रक्तस्राव", "hi-IN")
    assert "Severe headache" in hi["extracted"]["symptoms"]
    assert "Vaginal bleeding" in hi["extracted"]["symptoms"]

    ml = extract_visit_data("സീത, തലവേദന, കാഴ്ച മങ്ങൽ, കുട്ടി അനങ്ങുന്നില്ല", "ml-IN")
    assert "Absent fetal movement" in ml["extracted"]["symptoms"]
    assert "Headache" in ml["extracted"]["symptoms"]
    assert "Blurred vision" in ml["extracted"]["symptoms"]

    ta = extract_visit_data("மீனா, காய்ச்சல் மற்றும் இரத்தப்போக்கு", "ta-IN")
    assert "Fever" in ta["extracted"]["symptoms"]
    assert "Vaginal bleeding" in ta["extracted"]["symptoms"]


def test_actions_deduplicated_to_canonical_wording():
    """Near-duplicate action phrases collapse to one canonical intervention."""
    r1 = extract_visit_data(
        "Sunita, 8 months pregnant, BP 118 by 76, iron tablets given, next visit in two weeks",
        "en-IN",
    )
    assert r1["extracted"]["actions_taken"] == ["Iron & Folic Acid (IFA) tablets distributed"]

    r2 = extract_visit_data(
        "Anitha, calcium tablets provided, paracetamol syrup advised, breast feeding well, referred to PHC",
        "en-IN",
    )
    assert r2["extracted"]["actions_taken"] == [
        "Calcium supplements provided",
        "Paracetamol syrup advised",
        "Breastfeeding monitored and encouraged",
        "Referred to Primary Health Centre (PHC)",
    ]
