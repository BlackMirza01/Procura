import pytest
from app.config import Settings
from pydantic import ValidationError


def test_secret_key_is_required(monkeypatch):
    monkeypatch.delenv("PROCURA_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_placeholder_secret_is_rejected(monkeypatch):
    monkeypatch.setenv("PROCURA_SECRET_KEY", "dev-only-procura-secret-key-change-me-32b")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_demo_data_is_off_by_default(monkeypatch):
    monkeypatch.setenv("PROCURA_SECRET_KEY", "x" * 40)
    assert Settings(_env_file=None).seed_demo_data is False
