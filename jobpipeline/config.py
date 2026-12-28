from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    db_host: str
    db_port: int
    db_name: str
    db_user: str
    db_password: SecretStr
    db_ssl: bool = False

    environment: str = "development"
    ingest_schedule_utc: str = "02:15,14:15"
    db_migration_user: str | None = None
    db_migration_password: SecretStr | None = None

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )

    tracker_password_hash: SecretStr | None = None
    session_secret: SecretStr | None = None


settings = Settings()
