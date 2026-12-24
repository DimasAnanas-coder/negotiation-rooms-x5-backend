from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "Meeting Room Booking API"
    app_version: str = "1.0.0"
    debug: bool = False

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "negotiation_rooms"
    postgres_user: str = "negotiation_rooms"
    postgres_password: SecretStr = SecretStr("")

    jwt_secret_key: SecretStr = SecretStr("")
    jwt_access_token_expire_minutes: int = Field(default=30, gt=0)

    calendar_base_url: str = "http://127.0.0.1:9000"
    calendar_connect_timeout: float = Field(default=1.0, gt=0)
    calendar_read_timeout: float = Field(default=2.0, gt=0)
    calendar_max_attempts: int = Field(default=3, ge=1)
    calendar_retry_base_delay: float = Field(default=0.1, ge=0)
    calendar_retry_jitter: float = Field(default=0.1, ge=0)

    booking_expiration_check_interval: float = Field(default=10.0, gt=0, allow_inf_nan=False)


settings = Settings()
