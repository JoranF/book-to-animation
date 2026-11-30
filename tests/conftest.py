import pytest

from b2a import config


@pytest.fixture(autouse=True)
def _no_clarity_check(monkeypatch):
    """Most tests fake one Claude answer; the clarity check has its own tests."""
    monkeypatch.setattr(config, "CLARITY_MIN", 0)


@pytest.fixture(autouse=True)
def _no_fal(monkeypatch):
    """No test reaches fal.ai; the mesh tests fake it."""
    monkeypatch.delenv("FAL_KEY", raising=False)
