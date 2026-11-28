"""Unit test for frontend speech.js chunk deduplication logic."""
import os
import shutil
import subprocess

import pytest

SPEECH_JS_PATH = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "app", "static", "js", "speech.js"
)

def test_speech_js_deduplication_logic():
    """Tests SpeechRecognitionAdapter.shouldDropChunk via Node.js if available."""
    node_bin = shutil.which("node")
    if not node_bin:
        pytest.skip("Node.js is not installed in this environment")

    js_test = f"""
    const fs = require('fs');
    global.window = {{}};
    const code = fs.readFileSync({repr(SPEECH_JS_PATH)}, 'utf8');
    eval(code);
    const Adapter = global.window.SpeechRecognitionAdapter;

    // 1. Exact duplicate within 1000ms -> should drop (true)
    if (Adapter.shouldDropChunk("BP 120", "BP 120", 1500, 1000) !== true) {{
        throw new Error("Expected true for exact duplicate within 1s");
    }}

    // 2. Exact duplicate after 1000ms -> should NOT drop (false)
    if (Adapter.shouldDropChunk("BP 120", "BP 120", 2500, 1000) !== false) {{
        throw new Error("Expected false for exact duplicate >= 1s apart");
    }}

    // 3. Different chunk within 1000ms -> should NOT drop (false)
    if (Adapter.shouldDropChunk("BP 130", "BP 120", 1200, 1000) !== false) {{
        throw new Error("Expected false for different chunk");
    }}

    // 4. Empty previous chunk -> should NOT drop (false)
    if (Adapter.shouldDropChunk("BP 120", "", 1200, 1000) !== false) {{
        throw new Error("Expected false when previous chunk is empty");
    }}

    console.log("ALL_JS_DEDUP_TESTS_PASSED");
    """

    result = subprocess.run([node_bin, "-e", js_test], capture_output=True, text=True)
    assert result.returncode == 0, f"JS test failed: {result.stderr}"
    assert "ALL_JS_DEDUP_TESTS_PASSED" in result.stdout
