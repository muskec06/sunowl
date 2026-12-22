"""API settings from environment / .env (prefix SUNOWL_)."""

from __future__ import annotations

import logging
import secrets
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

from sunowl.db.engine import DEFAULT_URL

log = logging.getLogger("sunowl.api")
MIN_SECRET = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SUNOWL_", env_file=".env", extra="ignore")

    database_url: str = DEFAULT_URL
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "info"
    cors_origins: list[str] = []
    jwt_secret: str = ""  # required unless bound to loopback, see effective_secret()
    metrics_token: str = ""  # Prometheus /metrics bearer token; empty = endpoint disabled
    heartbeat: bool = True  # write the api process heartbeat (service_heartbeats)

    @property
    def loopback(self) -> bool:
        return self.host.startswith("127.") or self.host in ("localhost", "::1")


def effective_secret(s: Settings) -> str:
    """The signing key. Without a real one the API only runs on loopback, with a random key for this process:
    a key known from the repository would let anyone sign an admin session."""
    if len(s.jwt_secret) >= MIN_SECRET and "change-me" not in s.jwt_secret:
        return s.jwt_secret
    if not s.loopback:
        raise ValueError(
            f"SUNOWL_JWT_SECRET ayarlı değil, örnek değerde ya da {MIN_SECRET} karakterden kısa; sunucu {s.host} "
            "adresinde açılmaz. Üretmek için: openssl rand -hex 48"
        )
    log.warning("SUNOWL_JWT_SECRET yok: bu çalıştırma için rastgele anahtar (yeniden başlatınca oturumlar kapanır)")
    return secrets.token_hex(32)


@lru_cache
def get_settings() -> Settings:
    return Settings()
