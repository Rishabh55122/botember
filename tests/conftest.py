import os
import sys

import pytest

sys.path.insert(
    0, os.path.join(os.path.dirname(__file__), "..", "src")
)


@pytest.fixture(autouse=True)
def _isolated_env(tmp_path, monkeypatch):
    """No real keys, no touching the developer's ~/.botember."""
    for var in ("OPENROUTER_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("BOTEMBER_HOME", str(tmp_path / "botember-home"))
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key-not-real")
