from pathlib import Path

from fastapi.testclient import TestClient

from app.eval import EVAL_DATASET, run_evaluation
from app.main import app


def test_h1_eval_script_runs_all_40_cases(tmp_path: Path):
    """H1: Evaluation harness evaluates 40 labelled cases and writes markdown report."""
    out = tmp_path / "EVAL.md"
    summary = run_evaluation(str(out))
    assert summary["total_cases"] == len(EVAL_DATASET) == 40
    assert 0.0 <= summary["precision"] <= 1.0
    assert 0.0 <= summary["recall"] <= 1.0
    content = out.read_text(encoding="utf-8")
    assert "ASHA Bol Fallback Parser & Danger-Rules Evaluation" in content
    assert "Known Misses & Honest Limitations" in content


def test_h5_health_reports_engines_versions_and_timezone():
    """H5: /health and /api/health report active engines, versions, and timezone."""
    with TestClient(app) as client:
        for path in ("/health", "/api/health"):
            res = client.get(path)
            assert res.status_code == 200
            data = res.json()
            assert data["status"] == "healthy"
            assert data["version"]
            assert data["python_version"]
            assert data["app_timezone"] == "Asia/Kolkata"
            assert data["today_local"]
            assert data["services"]["extraction"] in ("gemini", "basic_rule_parser")
            assert data["services"]["rules_engine"] == "deterministic_checklist_v1"


def test_h4_demo_script_exists_with_lf_line_endings():
    """H4: scripts/demo.sh uses LF line endings and prints localhost:3000."""
    demo_sh = Path(__file__).resolve().parent.parent / "scripts" / "demo.sh"
    raw = demo_sh.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    assert "http://localhost:${PORT}" in text
