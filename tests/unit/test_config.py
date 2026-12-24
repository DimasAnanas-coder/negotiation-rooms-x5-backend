import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    for key in (
        "APP_NAME",
        "APP_VERSION",
        "DEBUG",
        "CALENDAR_BASE_URL",
        "CALENDAR_CONNECT_TIMEOUT",
        "CALENDAR_READ_TIMEOUT",
        "CALENDAR_MAX_ATTEMPTS",
        "CALENDAR_RETRY_BASE_DELAY",
        "CALENDAR_RETRY_JITTER",
        "BOOKING_EXPIRATION_CHECK_INTERVAL",
    ):
        monkeypatch.delenv(key, raising=False)
        monkeypatch.delenv(key.lower(), raising=False)


def test_default_settings():
    settings = Settings()
    assert settings.app_name == "Meeting Room Booking API"
    assert settings.app_version == "1.0.0"
    assert settings.debug is False
    assert settings.booking_expiration_check_interval == 10.0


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


def test_calendar_settings_from_environment(monkeypatch):
    monkeypatch.setenv("CALENDAR_BASE_URL", "http://calendar:9000")
    monkeypatch.setenv("CALENDAR_CONNECT_TIMEOUT", "0.5")
    monkeypatch.setenv("CALENDAR_READ_TIMEOUT", "4")
    monkeypatch.setenv("CALENDAR_MAX_ATTEMPTS", "2")

    settings = Settings()

    assert settings.calendar_base_url == "http://calendar:9000"
    assert settings.calendar_connect_timeout == 0.5
    assert settings.calendar_read_timeout == 4
    assert settings.calendar_max_attempts == 2


def test_booking_expiration_interval_from_environment(monkeypatch):
    monkeypatch.setenv("BOOKING_EXPIRATION_CHECK_INTERVAL", "2.5")
    assert Settings().booking_expiration_check_interval == 2.5


@pytest.mark.parametrize("value", ["0", "-1", "inf", "nan"])
def test_invalid_booking_expiration_interval_is_rejected(monkeypatch, value):
    monkeypatch.setenv("BOOKING_EXPIRATION_CHECK_INTERVAL", value)
    with pytest.raises(ValidationError):
        Settings()
