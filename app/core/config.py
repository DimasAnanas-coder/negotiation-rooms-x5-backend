from pydantic import SecretStr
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


settings = Settings()
