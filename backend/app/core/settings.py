from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env", extra="ignore", hide_input_in_errors=True
    )
    oracle_user: str = "CARBURANTES_API"
    oracle_password: str = Field(default="", repr=False)
    oracle_dsn: str = ""
    allowed_origin: str = "http://localhost:5173"
    secure_cookies: bool = False
    siges_production: bool = False
    oracle_simulation_enabled: bool = False
    smtp_host: str = ""
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: str = Field(default="", repr=False)
    smtp_sender: str = ""

    @model_validator(mode="after")
    def validate_web_config(self):
        origin = urlsplit(self.allowed_origin)
        port = origin.port  # También valida el formato y rango del puerto.
        if (origin.scheme not in {"http", "https"} or not origin.hostname or origin.username is not None
                or port == 0 or origin.netloc.endswith(":") or "\\" in origin.netloc
                or origin.path not in ("", "/") or origin.query or origin.fragment or "*" in origin.netloc
                or any(c.isspace() for c in self.allowed_origin)):
            raise ValueError("ALLOWED_ORIGIN debe contener un único origen web")
        self.allowed_origin = self.allowed_origin.rstrip("/")
        if self.siges_production:
            if origin.scheme != "https" or not self.secure_cookies:
                raise ValueError("Producción requiere HTTPS y cookies seguras")
            if (self.oracle_user.upper() != "CARBURANTES_API" or not self.oracle_password.strip()
                    or not self.oracle_dsn.strip()):
                raise ValueError("Configure la cuenta Oracle operativa")
        return self


settings = Settings()
