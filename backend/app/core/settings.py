from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env", extra="ignore"
    )
    oracle_user: str = "CARBURANTES_API"
    oracle_password: str = ""
    oracle_dsn: str = ""
    allowed_origin: str = "http://localhost:5173"
    secure_cookies: bool = False
    oracle_simulation_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_sender: str = ""


settings = Settings()
