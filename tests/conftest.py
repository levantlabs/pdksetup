import pytest


@pytest.fixture(autouse=True)
def _clear_pdk_env(monkeypatch):
    """Remove ambient PDK_ROOT and VOLARE_ROOT so tests start from a clean slate.

    Individual tests that need these variables set them explicitly via
    monkeypatch.setenv(), which takes effect after this fixture runs.
    """
    monkeypatch.delenv("PDK_ROOT", raising=False)
    monkeypatch.delenv("VOLARE_ROOT", raising=False)
