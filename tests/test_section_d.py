"""Comprehensive Section D tests: Gemini resilience, timeouts, de-identification, key redaction, and rate limiting."""
import json
import logging
import time
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from starlette.testclient import TestClient

from app import extractor
from app.config import settings
from app.main import app

client = TestClient(app)


def _mock_genai_client(side_effect=None, return_text=None, capture_calls=None):
    """Builds a mock google.genai.Client capturing model, contents, and http_options."""
    mock_models = MagicMock()

    def fake_generate_content(*, model, contents, config):
        if capture_calls is not None:
            capture_calls.append({"model": model, "contents": contents, "config": config})
        if side_effect is not None:
            if callable(side_effect):
                return side_effect()
            raise side_effect
        resp = MagicMock()
        if callable(return_text):
            type(resp).text = property(lambda self: return_text())
        else:
            resp.text = return_text
        return resp

    mock_models.generate_content.side_effect = fake_generate_content
    mock_client = MagicMock()
    mock_client.models = mock_models
    return mock_client


# D1: All 8 Gemini failure modes fall back gracefully
@pytest.mark.parametrize(
    "mode,kwargs",
    [
        ("timeout", {"side_effect": TimeoutError("Request timed out")}),
        ("http_429", {"side_effect": RuntimeError("429 RESOURCE_EXHAUSTED")}),
        ("http_500", {"side_effect": RuntimeError("500 Internal Server Error")}),
        ("dns_failure", {"side_effect": OSError("DNS lookup failed")}),
        ("malformed_json", {"return_text": "{not valid json"}),
        (
            "bad_schema",
            {
                "return_text": json.dumps(
                    {"beneficiary_name": "Radha", "beneficiary_type": "pregnant woman", "symptoms": "not-a-list"}
                )
            },
        ),
        ("empty_response", {"return_text": ""}),
        ("safety_blocked", {"return_text": lambda: (_ for _ in ()).throw(ValueError("Safety blocked"))}),
    ],
)
def test_d1_gemini_failure_modes_fall_back(mode, kwargs):
    orig_key = settings.gemini_api_key
    settings.gemini_api_key = "AIzaTestFakeKeyForUnitTestsOnly0000"
    mock_client = _mock_genai_client(**kwargs)

    try:
        with patch("google.genai.Client", return_value=mock_client):
            res = client.post(
                "/api/extract",
                json={
                    "transcript": "Radha ka BP 150 by 100 hai, sar mein dard aur dhundhla dikh raha hai",
                    "language": "hi-IN",
                },
            )
        assert res.status_code == 200, f"Mode {mode} failed: {res.text}"
        data = res.json()
        assert data["engine"] == "basic_rule_parser"
        assert data["fallback_notice"] is not None
        assert data["extracted"]["beneficiary_name"] == "Radha"
        assert len(data["danger_flags"]) >= 2
    finally:
        settings.gemini_api_key = orig_key


# D2: Total timeout cap & max 1 retry configured
def test_d2_gemini_timeout_cap_and_retry_config(monkeypatch):
    orig_key = settings.gemini_api_key
    settings.gemini_api_key = "AIzaTestFakeKeyForUnitTestsOnly0000"
    monkeypatch.setattr(extractor, "GEMINI_TOTAL_TIMEOUT_SECONDS", 0.25)

    client_init_kwargs = []

    def slow_generate():
        time.sleep(1.5)
        return SimpleNamespace(text="{}")

    mock_client = _mock_genai_client(side_effect=slow_generate)

    def fake_client_ctor(**kwargs):
        client_init_kwargs.append(kwargs)
        return mock_client

    try:
        start = time.monotonic()
        with patch("google.genai.Client", side_effect=fake_client_ctor):
            res = client.post(
                "/api/extract",
                json={"transcript": "Sunita, 8 months pregnant, BP 118 by 76", "language": "en-IN"},
            )
        elapsed = time.monotonic() - start
        assert elapsed < 1.2
        assert res.status_code == 200
        assert res.json()["engine"] == "basic_rule_parser"
        assert client_init_kwargs[0]["http_options"].timeout == extractor.GEMINI_ATTEMPT_TIMEOUT_MS
        assert client_init_kwargs[0]["http_options"].retry_options.attempts == 2
    finally:
        settings.gemini_api_key = orig_key


# D3: De-identification verified on mocked Gemini request payload across 4 scripts & longer sentences
@pytest.mark.parametrize(
    "transcript,secret_name,secret_phone",
    [
        ("Today I visited Sunita Sharma, 8 months pregnant, phone 9876543210, BP 118/76", "Sunita Sharma", "9876543210"),
        ("आज मैंने सुनीता से मुलाकात की, फोन +91 98765 43210, बीपी 118/76", "सुनीता", "98765 43210"),
        ("ഗർഭിണി അനിത, 7 മാസം, ഫോൺ 9876543210, ബിപി 118/76", "അനിത", "9876543210"),
        ("பயனாளி கவிதா, 6 மாதம், 9876543210, ரத்த அழுத்தம் 118/76", "கவிதா", "9876543210"),
    ],
)
def test_d3_deidentification_before_gemini_call_and_restore(transcript, secret_name, secret_phone):
    orig_key = settings.gemini_api_key
    settings.gemini_api_key = "AIzaTestFakeKeyForUnitTestsOnly0000"
    captured = []

    mock_json = json.dumps(
        {
            "beneficiary_name": "[BENEFICIARY_NAME]",
            "beneficiary_type": "pregnant woman",
            "visit_type": "Antenatal Care (ANC)",
            "pregnancy_months": 7,
            "bp_systolic": 118,
            "bp_diastolic": 76,
            "hemoglobin": 11.2,
            "symptoms": [],
            "actions_taken": ["IFA tablets given"],
            "next_visit_date": None,
        }
    )
    mock_client = _mock_genai_client(return_text=mock_json, capture_calls=captured)

    try:
        with patch("google.genai.Client", return_value=mock_client):
            res = client.post("/api/extract", json={"transcript": transcript})
        assert res.status_code == 200
        data = res.json()
        assert data["engine"] == "gemini"
        assert data["deidentified"] is True

        # Request sent to Gemini must NOT contain real name or phone number
        sent_prompt = captured[0]["contents"]
        assert secret_name not in sent_prompt
        assert secret_phone not in sent_prompt
        assert "[BENEFICIARY_NAME]" in sent_prompt
        assert "[PHONE_NUMBER]" in sent_prompt

        # Original name is restored locally
        assert data["extracted"]["beneficiary_name"] == secret_name
    finally:
        settings.gemini_api_key = orig_key


# D4: Untrusted Gemini output sanitized and deterministic danger rules enforced
def test_d4_gemini_output_validated_and_danger_flags_never_from_model():
    orig_key = settings.gemini_api_key
    settings.gemini_api_key = "AIzaTestFakeKeyForUnitTestsOnly0000"

    untrusted_json = json.dumps(
        {
            "beneficiary_name": "Radha",
            "beneficiary_type": "pregnant woman",
            "bp_systolic": 300,  # implausible!
            "bp_diastolic": 200,  # implausible!
            "hemoglobin": 70,  # implausible!
            "symptoms": ["bleeding"],
            "actions_taken": [],
            "danger_flags": ["FAKE MODEL DIAGNOSIS"],  # must be ignored!
        }
    )
    mock_client = _mock_genai_client(return_text=untrusted_json)

    try:
        with patch("google.genai.Client", return_value=mock_client):
            res = client.post(
                "/api/extract",
                json={"transcript": "Radha ka heavy bleeding hai"},
            )
        assert res.status_code == 200
        data = res.json()
        assert data["extracted"]["bp_systolic"] is None
        assert data["extracted"]["hemoglobin"] is None
        assert len(data["plausibility_warnings"]) >= 2
        assert "FAKE MODEL DIAGNOSIS" not in data["danger_flags"]
        assert any("Heavy Vaginal Bleeding" in f for f in data["danger_flags"])
    finally:
        settings.gemini_api_key = orig_key


# D5: GEMINI_MODEL env var honored & invalid model falls back cleanly
def test_d5_custom_and_invalid_gemini_model():
    orig_key = settings.gemini_api_key
    orig_model = settings.gemini_model
    settings.gemini_api_key = "AIzaTestFakeKeyForUnitTestsOnly0000"
    settings.gemini_model = "nonexistent-model-xyz"
    captured = []

    mock_client = _mock_genai_client(
        side_effect=RuntimeError("404 models/nonexistent-model-xyz is not found"),
        capture_calls=captured,
    )
    try:
        with patch("google.genai.Client", return_value=mock_client):
            res = client.post(
                "/api/extract",
                json={"transcript": "Sunita, 8 months pregnant, BP 118 by 76"},
            )
        assert res.status_code == 200
        assert captured[0]["model"] == "nonexistent-model-xyz"
        assert res.json()["engine"] == "basic_rule_parser"
    finally:
        settings.gemini_api_key = orig_key
        settings.gemini_model = orig_model


# D6: API key never appears in /health, logs, or error messages
def test_d6_api_key_never_leaks_in_health_logs_or_errors(caplog):
    orig_key = settings.gemini_api_key
    fake_key = "AIzaSySuperSecretFakeKey987654321"
    settings.gemini_api_key = fake_key

    mock_client = _mock_genai_client(
        side_effect=RuntimeError(f"Connection failed for https://api.example.com?key={fake_key}")
    )

    try:
        h = client.get("/health")
        assert fake_key not in h.text
        assert "AIza" not in h.text

        with caplog.at_level(logging.WARNING), patch("google.genai.Client", return_value=mock_client):
            res = client.post("/api/extract", json={"transcript": "Sunita, 8 months pregnant, BP 118 by 76"})
        assert res.status_code == 200
        assert fake_key not in res.text
        for rec in caplog.records:
            assert fake_key not in rec.getMessage()
    finally:
        settings.gemini_api_key = orig_key


# D7: Rate limiting on /api/extract (30/min -> 31st returns 429)
def test_d7_extract_rate_limit_429():
    for i in range(30):
        res = client.post("/api/extract", json={"transcript": f"Sunita BP 118 by 76 visit {i}"})
        assert res.status_code == 200

    blocked = client.post("/api/extract", json={"transcript": "Sunita BP 118 by 76 visit 31"})
    assert blocked.status_code == 429
    assert "Too many extraction requests" in blocked.json()["detail"]
