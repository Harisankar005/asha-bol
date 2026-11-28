"""Unit tests for ASHA Bol health and initialization."""
from starlette.testclient import TestClient

from app.main import app

client = TestClient(app)

def test_health_endpoint_no_keys():
    """Verify /health returns 200 and defaults to basic fallback when no keys are set."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["app"] == "ASHA Bol"
    assert "services" in data
    assert data["services"]["speech"] == "browser_web_speech"
    assert data["services"]["extraction"] == "basic_rule_parser"
    assert data["services"]["gemini_configured"] is False
    assert "disclaimer" in data

def test_api_health_endpoint():
    """Verify /api/health returns matching health payload."""
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "healthy"

def test_main_screen_loads():
    """Verify root / returns 200 and loads the HTML main screen without any keys."""
    response = client.get("/")
    assert response.status_code == 200
    assert "ASHA Bol" in response.text
    assert "Beneficiary Informed Consent" in response.text
    assert "Spoken Visit Note" in response.text
