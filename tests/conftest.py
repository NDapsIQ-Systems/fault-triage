import pytest


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Tests never call a model, even if a key is set on this machine."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
