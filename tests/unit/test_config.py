import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in ("APP_NAME", "APP_VERSION", "DEBUG"):
        monkeypatch.delenv(key, raising=False)
        monkeypatch.delenv(key.lower(), raising=False)


def test_default_settings():
    settings = Settings()
    assert settings.app_name == "Meeting Room Booking API"
    assert settings.app_version == "1.0.0"
    assert settings.debug is False


def test_settings_from_dotenv(tmp_path):
    (tmp_path / ".env").write_text(
        'APP_NAME="Test API"\nAPP_VERSION=2.0.0\nDEBUG=true\n', encoding="utf-8"
    )
    settings = Settings()
    assert settings.app_name == "Test API"
    assert settings.app_version == "2.0.0"
    assert settings.debug is True


def test_environment_overrides_dotenv(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("DEBUG=true\n", encoding="utf-8")
    monkeypatch.setenv("DEBUG", "false")
    assert Settings().debug is False


def test_invalid_debug_is_rejected(monkeypatch):
    monkeypatch.setenv("DEBUG", "invalid")
    with pytest.raises(ValidationError):
        Settings()
