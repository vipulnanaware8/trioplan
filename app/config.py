"""Application settings, read only from environment variables or a local `.env` file."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed runtime configuration.

    Secrets are stored as `SecretStr`, so they are masked in logs, reprs and error messages.
    """

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    gemini_api_key: SecretStr | None = None
    gemini_model: str = Field(default="gemini-flash-latest", min_length=1)
    llm_timeout_seconds: float = Field(default=20.0, gt=0, le=60)
    max_revisions: int = Field(default=2, ge=0, le=3)
    request_timeout_seconds: float = Field(default=45.0, gt=0, le=120)
    rate_limit_per_minute: int = Field(default=10, ge=1, le=1000)
    max_body_bytes: int = Field(default=8192, ge=1024, le=65536)
    # Proxies in front of the app that append to X-Forwarded-For (1 on Cloud Run, 0 locally).
    trusted_proxy_hops: int = Field(default=0, ge=0, le=3)

    @property
    def is_production(self) -> bool:
        """Return True when running in the deployed production environment."""
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, created once on first use."""
    return Settings()
