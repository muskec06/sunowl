"""Live stream over WebSocket (/ws).

The collector NOTIFYs channel 'live' with {"org", "devices": [ids]} whenever measurements or
device status change. The hub coalesces notifications for ``interval_s`` (1 s), loads the
current device summaries and pushes each subscribed client only the fields that changed since
what that client last received.

Protocol: client -> {"subscribe": [site_id, ...]}; server -> {"type": "snapshot", "devices": {id: {...}}}
then {"type": "delta", "ts": ..., "devices": {id: {changed fields}}}; errors -> {"type": "error", "message"}.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

import asyncpg
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from sunowl.api.auth import ACCESS_COOKIE, needs_2fa_setup, valid_user
from sunowl.api.security import decode_token
from sunowl.db.writer import NOTIFY_CHANNEL, plain_dsn

log = logging.getLogger("sunowl.api.live")
router = APIRouter()

FIELDS = ("ac_power_w", "energy_day_wh", "state", "alarm", "temp_inverter_c")
SUMMARY_SQL = """
SELECT d.id, g.site_id, d.org_id, d.kind, COALESCE(s.status, 'unknown') AS status, s.last_seen, s.last_values
FROM devices d JOIN gateways g ON g.id = d.gateway_id LEFT JOIN device_status s ON s.device_id = d.id
WHERE d.org_id = $1 AND {cond}
"""

Summary = dict[str, Any]


def summarize(row: asyncpg.Record) -> Summary:
    lv: dict[str, Any] = json.loads(row["last_values"]) if row["last_values"] else {}
    out: Summary = {
        "site_id": row["site_id"],
        "kind": row["kind"],
        "status": row["status"],
        "last_seen": row["last_seen"].isoformat() if row["last_seen"] else None,
    }
    out.update({k: lv.get(k) for k in FIELDS})
    return out


def delta(old: Summary | None, new: Summary) -> Summary:
    if old is None:
        return dict(new)
    return {k: v for k, v in new.items() if old.get(k) != v}


@dataclass(eq=False)
class Client:
    ws: WebSocket
    org_id: str
    sites: set[int] = field(default_factory=lambda: set[int]())
    sent: dict[int, Summary] = field(default_factory=lambda: dict[int, Summary]())
    queue: asyncio.Queue[dict[str, Any]] = field(default_factory=lambda: asyncio.Queue[dict[str, Any]](maxsize=100))


class LiveHub:
    def __init__(self, url: str, *, interval_s: float = 1.0) -> None:
        self.dsn = plain_dsn(url)
        self.interval_s = interval_s
        self.clients: set[Client] = set()
        self._dirty: dict[str, set[int]] = {}
        self._task: asyncio.Task[None] | None = None
        self._listener: Any = None
        self._wake = asyncio.Event()

    # ---- lifecycle -----------------------------------------------------------
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._run(), name="live-hub")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self._close_listener()

    async def _close_listener(self) -> None:
        if self._listener is not None:
            with contextlib.suppress(Exception):
                await self._listener.close()
            self._listener = None

    def _on_notify(self, _conn: Any, _pid: int, _channel: str, payload: str) -> None:
        try:
            data = json.loads(payload)
            devices = data.get("devices")
            org = str(data["org"])
        except (ValueError, KeyError, TypeError):
            return
        ids = self._dirty.setdefault(org, set())
        if isinstance(devices, list):
            ids.update(int(d) for d in devices)  # pyright: ignore[reportUnknownArgumentType,reportUnknownVariableType]
        else:
            ids.add(-1)  # "many": refresh everything for this org
        self._wake.set()

    async def _run(self) -> None:
        while True:
            try:
                if self._listener is None or self._listener.is_closed():
                    self._listener = await asyncpg.connect(self.dsn, timeout=5)
                    await self._listener.add_listener(NOTIFY_CHANNEL, self._on_notify)
                await self._wake.wait()
                await asyncio.sleep(self.interval_s)  # coalesce bursts
                self._wake.clear()
                dirty, self._dirty = self._dirty, {}
                for org, ids in dirty.items():
                    await self._push(org, None if -1 in ids else ids)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("live hub: %s; retrying", e)
                await self._close_listener()
                await asyncio.sleep(2)

    # ---- data ----------------------------------------------------------------
    async def load(
        self, org: str, *, device_ids: set[int] | None = None, sites: set[int] | None = None
    ) -> dict[int, tuple[int, Summary]]:
        conn = await asyncpg.connect(self.dsn, timeout=5)
        try:
            if device_ids is not None:
                rows = await conn.fetch(SUMMARY_SQL.format(cond="d.id = ANY($2::int[])"), org, list(device_ids))
            elif sites is not None:
                rows = await conn.fetch(SUMMARY_SQL.format(cond="g.site_id = ANY($2::int[])"), org, list(sites))
            else:
                rows = await conn.fetch(SUMMARY_SQL.format(cond="TRUE"), org)
        finally:
            await conn.close()
        return {r["id"]: (r["site_id"], summarize(r)) for r in rows}

    async def _push(self, org: str, ids: set[int] | None) -> None:
        targets = [c for c in self.clients if c.org_id == org and c.sites]
        if not targets:
            return
        current = await self.load(org, device_ids=ids)
        ts = datetime.now(UTC).isoformat()
        for c in targets:
            changes: dict[str, Summary] = {}
            for dev_id, (site_id, summ) in current.items():
                if site_id not in c.sites:
                    continue
                d = delta(c.sent.get(dev_id), summ)
                if d:
                    changes[str(dev_id)] = d
                    c.sent[dev_id] = summ
            if changes:
                with contextlib.suppress(asyncio.QueueFull):  # slow client: drop, next snapshot resyncs
                    c.queue.put_nowait({"type": "delta", "ts": ts, "devices": changes})

    async def subscribe(self, c: Client, site_ids: list[int]) -> dict[str, Any]:
        current = await self.load(c.org_id, sites=set(site_ids))
        valid = {site for site, _ in current.values()}
        c.sites = valid
        c.sent = {dev: summ for dev, (_, summ) in current.items()}
        return {"type": "snapshot", "sites": sorted(valid), "devices": {str(k): v for k, v in c.sent.items()}}


def _ws_user(ws: WebSocket) -> dict[str, Any] | None:
    token = ws.query_params.get("token") or ws.cookies.get(ACCESS_COOKIE)
    secret: str = ws.app.state.settings.jwt_secret
    return decode_token(secret, token, "access") if token else None


@router.websocket("/ws")
async def live_ws(ws: WebSocket) -> None:
    claims = _ws_user(ws)
    await ws.accept()  # accept first so browsers see the 4401 close code instead of a bare HTTP 403
    if claims is not None:  # deactivated user / suspended org: the token alone is not enough
        async with ws.app.state.sessions() as session:
            user = await valid_user(session, claims)
            if user is None or user.must_change_password or await needs_2fa_setup(session, user):
                claims = None
    if claims is None:
        await ws.close(code=4401, reason="kimlik doğrulama gerekli")
        return
    hub: LiveHub = ws.app.state.live
    hub.start()
    client = Client(ws, str(claims["org"]))
    hub.clients.add(client)

    async def sender() -> None:
        while True:
            await ws.send_json(await client.queue.get())

    send_task = asyncio.create_task(sender())
    try:
        while True:
            msg = await ws.receive_json()
            sites = msg.get("subscribe") if isinstance(msg, dict) else None
            if not isinstance(sites, list) or not all(isinstance(s, int) for s in sites):  # pyright: ignore[reportUnknownVariableType]
                await client.queue.put({"type": "error", "message": 'beklenen: {"subscribe": [saha_id, ...]}'})
                continue
            await client.queue.put(await hub.subscribe(client, sites))  # pyright: ignore[reportUnknownArgumentType]
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        hub.clients.discard(client)
        send_task.cancel()
        with contextlib.suppress(asyncio.CancelledError, Exception):
            await send_task
