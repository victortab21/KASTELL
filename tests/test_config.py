import pytest

from kastell.config import load_settings, mask_secret


def test_defaults_when_env_is_empty(monkeypatch):
    for var in ["LLM_BASE_URL", "LLM_ENABLED", "KASTELL_RETENTION_DAYS", "KASTELL_DATA_DIR"]:
        monkeypatch.delenv(var, raising=False)
    s = load_settings(env_file=None)
    assert s.llm_base_url == "http://localhost:11434/v1"
    assert s.llm_enabled is True
    assert s.retention_days == 7
    assert str(s.data_dir) == "data"


def test_environment_overrides_defaults(monkeypatch):
    monkeypatch.setenv("LLM_ENABLED", "false")
    monkeypatch.setenv("KASTELL_RETENTION_DAYS", "3")
    s = load_settings(env_file=None)
    assert s.llm_enabled is False
    assert s.retention_days == 3


@pytest.mark.skip(reason="TODO(victor): implement mask_secret, then delete this line")
def test_mask_secret():
    assert mask_secret("") == "(not set)"
    assert mask_secret("short") == "****"
    assert mask_secret("12345678") == "****"
    assert mask_secret("sk-abcdef123456") == "sk-a…3456"
