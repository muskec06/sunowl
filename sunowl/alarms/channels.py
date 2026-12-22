"""Notification channels: Telegram bot, SMTP e-mail and a fake channel for tests / test mode (Faz 5/03).

Secrets come from the environment / .env (``SUNOWL_TELEGRAM_BOT_TOKEN``, ``SUNOWL_SMTP_*``), never from fleet.yaml.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import smtplib
from collections.abc import Sequence
from dataclasses import dataclass, field
from email.message import EmailMessage
from typing import Protocol

import httpx
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

log = logging.getLogger(__name__)


class ChannelError(Exception):
    pass


class Channel(Protocol):
    async def send(self, to: str, subject: str, text: str) -> None: ...


class NotifySecrets(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SUNOWL_", env_file=".env", extra="ignore")

    telegram_bot_token: SecretStr | None = None
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    smtp_starttls: bool = True  # port 465 always uses implicit TLS


@dataclass
class FakeChannel:
    """Records messages instead of sending them; ``fail`` makes every send raise (retry tests)."""

    name: str = "fake"
    sent: list[tuple[str, str, str]] = field(default_factory=lambda: [])
    fail: bool = False

    async def send(self, to: str, subject: str, text: str) -> None:
        if self.fail:
            raise ChannelError(f"{self.name}: simulated failure")
        self.sent.append((to, subject, text))
        log.info("[%s] -> %s: %s", self.name, to, subject)


class TelegramChannel:
    def __init__(self, token: str, client: httpx.AsyncClient | None = None, base: str = "https://api.telegram.org"):
        self._url = f"{base}/bot{token}/sendMessage"
        self._client = client or httpx.AsyncClient(timeout=15)

    async def send(self, to: str, subject: str, text: str) -> None:
        try:
            r = await self._client.post(
                self._url, json={"chat_id": to, "text": text[:4000], "disable_web_page_preview": True}
            )
        except httpx.HTTPError as e:
            raise ChannelError(f"telegram: {type(e).__name__}") from None  # the URL holds the token: never log it
        if r.status_code != 200:
            desc = ""
            with contextlib.suppress(ValueError):
                desc = str(r.json().get("description", ""))
            raise ChannelError(f"telegram {r.status_code}: {desc}"[:200])

    async def aclose(self) -> None:
        await self._client.aclose()


class EmailChannel:
    def __init__(
        self,
        host: str,
        port: int,
        sender: str,
        user: str | None = None,
        password: str | None = None,
        starttls: bool = True,
        smtp: type[smtplib.SMTP] = smtplib.SMTP,
        smtp_ssl: type[smtplib.SMTP_SSL] = smtplib.SMTP_SSL,
    ) -> None:
        self.host, self.port, self.sender = host, port, sender
        self.user, self.password, self.starttls = user, password, starttls
        self._smtp, self._smtp_ssl = smtp, smtp_ssl

    def message(
        self, to: str, subject: str, text: str, attachments: Sequence[tuple[str, str, bytes]] = ()
    ) -> EmailMessage:
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = self.sender, to, subject
        m.set_content(text)
        for filename, mime, data in attachments:
            maintype, subtype = mime.split(";")[0].split("/", 1)
            m.add_attachment(data, maintype=maintype, subtype=subtype, filename=filename)
        return m

    def _send(self, msg: EmailMessage) -> None:
        conn: smtplib.SMTP = (
            self._smtp_ssl(self.host, self.port, timeout=20)
            if self.port == 465
            else self._smtp(self.host, self.port, timeout=20)
        )
        with conn:
            if self.port != 465 and self.starttls:
                conn.starttls()
            if self.user and self.password:
                conn.login(self.user, self.password)
            conn.send_message(msg)

    async def send(self, to: str, subject: str, text: str, attachments: Sequence[tuple[str, str, bytes]] = ()) -> None:
        """``to`` may list several addresses separated by commas; attachments: (filename, mime type, bytes)."""
        try:
            await asyncio.to_thread(self._send, self.message(to, subject, text, attachments))
        except (smtplib.SMTPException, OSError, ValueError) as e:  # ValueError: malformed address or subject
            raise ChannelError(f"smtp: {type(e).__name__}: {e}"[:200]) from None


def build_channels(secrets: NotifySecrets, *, test: bool = False) -> dict[str, Channel]:
    """Channels that are configured. ``test`` replaces every channel with a logging fake."""
    if test:
        return {n: FakeChannel(n) for n in ("telegram", "email", "fake")}
    out: dict[str, Channel] = {"fake": FakeChannel()}
    if secrets.telegram_bot_token is not None:
        out["telegram"] = TelegramChannel(secrets.telegram_bot_token.get_secret_value())
    if secrets.smtp_host and secrets.smtp_from:
        out["email"] = EmailChannel(
            secrets.smtp_host,
            secrets.smtp_port,
            secrets.smtp_from,
            secrets.smtp_user,
            secrets.smtp_password.get_secret_value() if secrets.smtp_password else None,
            secrets.smtp_starttls,
        )
    return out
