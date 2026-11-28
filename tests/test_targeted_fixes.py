"""Targeted regression tests for list negation scope, RATE_LIMIT_PER_MINUTE, and TRUST_PROXY_HEADERS."""

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.danger_rules import evaluate_danger_signs_detailed
from app.extractor import extract_visit_data
from app.main import app, reset_extract_rate_limiter


@pytest.mark.parametrize(
    "transcript,beneficiary_type,expected_flag",
    [
        # Negative cases across comma-separated and conjunction lists in 4 languages
        ("no bleeding, no headache, no fever, BP 118/76", "newborn", False),
        ("no bleeding or headache", "pregnant woman", False),
        ("without fits and bleeding, BP 116/74", "pregnant woman", False),
        ("denies convulsions, bleeding, or severe fever", "newborn", False),
        ("no high fever or blurred vision, no fits", "pregnant woman", False),
        ("रक्तस्राव, बुखार या दौरा कुछ नहीं है", "newborn", False),
        ("खून, बुखार, सिर दर्द कुछ नहीं", "newborn", False),
        ("khoon, bukhar, sar dard kuch nahi", "newborn", False),
        ("bina bukhar aur bina daura", "newborn", False),
        ("രക്തസ്രാവം, പനി, തലവേദന ഒന്നുമില്ല", "newborn", False),
        ("രക്തസ്രാവം അല്ലെങ്കിൽ അപസ്മാരം ഇല്ല", "pregnant woman", False),
        ("இரத்தப்போக்கு, காய்ச்சல், தலைவலி எதுவும் இல்லை", "newborn", False),
        ("இரத்தப்போக்கு அல்லது வலிப்பு இல்லை", "pregnant woman", False),
        ("fetal movement is normal, no bleeding or headache", "pregnant woman", False),
        # Positive cases that MUST STILL flag
        ("no fetal movement since morning", "pregnant woman", True),
        ("no bleeding, but convulsions reported", "pregnant woman", True),
        ("bleeding hai, bukhar nahi hai", "newborn", True),
        ("bleeding, fever, sar dard hai", "newborn", True),
        ("khoon aa raha hai, par daura nahi hai", "pregnant woman", True),
        ("रक्तस्राव हो रहा है, पर बुखार नहीं है", "pregnant woman", True),
        ("severe headache and blurred vision noted", "pregnant woman", True),
        ("തലവേദന, കാഴ്ച മങ്ങൽ ഉണ്ട്", "pregnant woman", True),
        ("கடும் காய்ச்சல் உள்ளது", "pregnant woman", True),
    ],
)
def test_list_negation_scope_multilingual(transcript: str, beneficiary_type: str, expected_flag: bool):
    """List negations suppress bare coordinate items across 4 languages without masking true positives."""
    details = evaluate_danger_signs_detailed(
        {
            "beneficiary_type": beneficiary_type,
            "raw_transcript": transcript,
            "symptoms": [],
        }
    )
    if expected_flag:
        assert len(details) >= 1, f"Expected danger flag for: {transcript}"
    else:
        assert details == [], f"Unexpected danger flag for: {transcript} -> {details}"


def test_extract_does_not_add_negated_symptoms_to_list():
    """Fallback parser must not populate negated symptoms that later re-trigger danger rules."""
    res = extract_visit_data(
        "Lakshmi, 7 months pregnant, no bleeding, no headache, fetal movement is normal, BP 118/76",
        language="en-IN",
    )
    assert res["extracted"]["symptoms"] == []
    assert res["danger_flags"] == []


def test_rate_limit_per_minute_configurable(monkeypatch):
    """RATE_LIMIT_PER_MINUTE controls when /api/extract returns HTTP 429."""
    monkeypatch.setattr(settings, "rate_limit_per_minute", 3)
    reset_extract_rate_limiter()
    with TestClient(app) as client:
        for _ in range(3):
            r = client.post(
                "/api/extract",
                json={"transcript": "Sunita, 8 months pregnant, BP 118/76", "language": "en-IN"},
            )
            assert r.status_code == 200
        blocked = client.post(
            "/api/extract",
            json={"transcript": "Sunita, 8 months pregnant, BP 118/76", "language": "en-IN"},
        )
        assert blocked.status_code == 429
        assert "limit: 3 per minute" in blocked.json()["detail"]


def test_trust_proxy_headers_controls_xff_rate_limit(monkeypatch):
    """TRUST_PROXY_HEADERS=false ignores X-Forwarded-For; true uses first X-Forwarded-For IP."""
    monkeypatch.setattr(settings, "rate_limit_per_minute", 2)
    payload = {"transcript": "Sunita, 8 months pregnant, BP 118/76", "language": "en-IN"}

    # When TRUST_PROXY_HEADERS is False, differing XFF headers still hit same testclient bucket
    monkeypatch.setattr(settings, "trust_proxy_headers", False)
    reset_extract_rate_limiter()
    with TestClient(app) as client:
        assert client.post("/api/extract", json=payload, headers={"X-Forwarded-For": "10.0.0.1"}).status_code == 200
        assert client.post("/api/extract", json=payload, headers={"X-Forwarded-For": "10.0.0.2"}).status_code == 200
        assert client.post("/api/extract", json=payload, headers={"X-Forwarded-For": "10.0.0.3"}).status_code == 429

    # When TRUST_PROXY_HEADERS is True, each distinct first XFF hop gets its own rate bucket
    monkeypatch.setattr(settings, "trust_proxy_headers", True)
    reset_extract_rate_limiter()
    with TestClient(app) as client:
        assert client.post("/api/extract", json=payload, headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.1"}).status_code == 200
        assert client.post("/api/extract", json=payload, headers={"X-Forwarded-For": "203.0.113.10, 10.0.0.2"}).status_code == 200
        assert client.post("/api/extract", json=payload, headers={"X-Forwarded-For": "203.0.113.10"}).status_code == 429
        # Different client IP in first XFF slot is NOT rate-limited
        assert client.post("/api/extract", json=payload, headers={"X-Forwarded-For": "203.0.113.11, 10.0.0.1"}).status_code == 200
