"""One logging setup for every process: plain text for a terminal, JSON lines for containers (D-083).

``SUNOWL_LOG_FORMAT=json`` (set in deploy/docker-compose.yml) or ``text`` (default); ``SUNOWL_LOG_LEVEL`` overrides
the level a command asks for. JSON lines carry ts (UTC ISO), level, logger, msg, the process name and any
``extra={...}`` fields, so a log shipper can index them without parsing.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import UTC, datetime
from typing import Any

_STD = set(logging.LogRecord("", 0, "", 0, "", None, None).__dict__) | {"message", "asctime", "taskName"}


class JsonFormatter(logging.Formatter):
    def __init__(self, process: str = "") -> None:
        super().__init__()
        self.process = process

    def format(self, record: logging.LogRecord) -> str:
        out: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if self.process:
            out["process"] = self.process
        for k, v in record.__dict__.items():
            if k not in _STD and not k.startswith("_"):
                out[k] = v
        if record.exc_info:
            out["exc"] = self.formatException(record.exc_info)
        return json.dumps(out, ensure_ascii=False, default=str)


TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def setup_logging(level: int = logging.INFO, process: str = "", fmt: str | None = None) -> None:
    """Configure the root logger once per process (replaces earlier handlers)."""
    fmt = (fmt or os.environ.get("SUNOWL_LOG_FORMAT", "text")).lower()
    env_level = os.environ.get("SUNOWL_LOG_LEVEL")
    if env_level:
        level = logging.getLevelNamesMapping().get(env_level.upper(), level)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(JsonFormatter(process) if fmt == "json" else logging.Formatter(TEXT_FORMAT))
    root = logging.getLogger()
    for h in list(root.handlers):
        root.removeHandler(h)
    root.addHandler(handler)
    root.setLevel(level)
