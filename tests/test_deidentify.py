"""Unit tests for privacy de-identification and local field restoration."""
import pytest
from app.deidentify import deidentify_transcript, restore_extracted_name

def test_deidentify_phone_number():
    """Verify phone numbers are masked before sending to LLM."""
    text = "Call beneficiary Sunita on 9876543210 regarding next vaccination."
    deidentified, mapping = deidentify_transcript(text)
    
    assert "9876543210" not in deidentified
    assert "[PHONE_NUMBER]" in deidentified
    assert mapping["has_pii"] is True

def test_deidentify_beneficiary_name():
    """Verify names are replaced with [BENEFICIARY_NAME] placeholder."""
    text = "Sunita, 8 months pregnant, BP 130 by 90"
    deidentified, mapping = deidentify_transcript(text)
    
    assert "Sunita" not in deidentified
    assert "[BENEFICIARY_NAME]" in deidentified
    assert mapping["original_name"] == "Sunita"

def test_restore_extracted_name():
    """Verify original name is restored into extracted record locally."""
    mapping = {
        "original_name": "Sunita",
        "has_pii": True
    }
    extracted = {
        "beneficiary_name": "[BENEFICIARY_NAME]",
        "bp_systolic": 130,
        "bp_diastolic": 90
    }
    restored = restore_extracted_name(extracted, mapping)
    assert restored["beneficiary_name"] == "Sunita"

def test_no_name_remains_empty():
    """Verify that when no name was in the transcript, it remains empty and is never guessed."""
    text = "BP 120 by 80, 5 months pregnant, calcium tablets provided"
    deidentified, mapping = deidentify_transcript(text)
    
    assert mapping["original_name"] is None
    
    extracted = {
        "beneficiary_name": "",
        "bp_systolic": 120,
        "bp_diastolic": 80
    }
    restored = restore_extracted_name(extracted, mapping)
    assert restored["beneficiary_name"] == ""
