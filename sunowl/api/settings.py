"""API settings from environment / .env (prefix SUNOWL_)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from sunowl.db.engine import DEFAULT_URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SUNOWL_", env_file=".env", extra="ignore")

    database_url: str = DEFAULT_URL
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "info"
    cors_origins: list[str] = []
    jwt_secret: str = "dev-only-insecure-secret-change-me-in-env"  # must be overridden in production (.env)


@lru_cache
def get_settings() -> Settings:
    return Settings()
