"""Fault injection for the simulator: API + a JSON-lines control port.

Commands (one JSON object per line), answered with {"ok": true} or {"ok": false, "error": ...}:
  {"op": "inject", "kind": "unresponsive|busy|alarm|underperform", "gateway": "GES01-GW1", "slave": 11,
   "code": 23, "factor": 0.6}
  {"op": "inject", "kind": "string", "gateway": "GES01-GW1", "slave": 11, "string": "1B", "factor": 0}
  {"op": "inject", "kind": "fuse_status", "gateway": "GES01-GW1", "slave": 11, "word": 1, "value": 4}
  {"op": "inject", "kind": "gateway_down|slow_line", "gateway": "GES01-GW1", "delay_ms": 400}
  {"op": "clear", "gateway": "GES01-GW1", "slave": 11}   # slave/gateway optional -> broader scope
  {"op": "truth"}
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from sunowl.sim.fleet import SimFleet

DEVICE_FAULTS = {"unresponsive", "busy", "alarm", "underperform", "string", "fuse_status"}
GATEWAY_FAULTS = {"gateway_down", "slow_line"}


class FaultController:
    def __init__(self, fleet: SimFleet) -> None:
        self.fleet = fleet
        self._default_delay = {c: g.delay_s for c, g in fleet.gateways.items()}

    async def inject(self, kind: str, gateway: str, slave: int | None = None, **kw: Any) -> None:
        gw = self.fleet.gateways[gateway]
        if kind in DEVICE_FAULTS:
            if slave is None:
                raise ValueError(f"{kind} için slave gerekli")
            dev = gw.devices[slave]
            if kind == "unresponsive":
                dev.unresponsive = True
            elif kind == "busy":
                dev.busy = True
            elif kind == "alarm":
                dev.set_alarm(int(kw.get("code", 23)))
            elif kind == "string":  # {"string": "1B", "factor": 0} -> open string / blown fuse
                s = str(kw.get("string", ""))
                if s not in dev.string_weight:
                    raise ValueError(f"bilinmeyen string: {s}")
                dev.string_factor[s] = float(kw.get("factor", 0.0))
            elif kind == "fuse_status":  # {"word": 1, "value": 4} -> board status word (1-based)
                dev.fuse_status[int(kw.get("word", 1)) - 1] = int(kw.get("value", 1))
            else:
                dev.underperform = float(kw.get("factor", 0.6))
        elif kind == "gateway_down":
            await gw.stop()
        elif kind == "slow_line":
            gw.delay_s = float(kw.get("delay_ms", 400)) / 1000
        else:
            raise ValueError(f"bilinmeyen hata tipi: {kind}")

    async def clear(self, gateway: str | None = None, slave: int | None = None) -> None:
        for code, gw in self.fleet.gateways.items():
            if gateway not in (None, code):
                continue
            for sid, dev in gw.devices.items():
                if slave in (None, sid):
                    dev.clear_faults()
            if slave is None:
                gw.delay_s = self._default_delay[code]
                if not gw.running:
                    host, port = gw.bound
                    await gw.start(host, port)

    async def handle(self, cmd: dict[str, Any]) -> dict[str, Any]:
        try:
            op = cmd.get("op")
            args = {k: v for k, v in cmd.items() if k != "op"}
            if op == "inject":
                await self.inject(**args)
            elif op == "clear":
                await self.clear(args.get("gateway"), args.get("slave"))
            elif op == "truth":
                return {"ok": True, "truth": self.fleet.truth()}
            else:
                raise ValueError(f"bilinmeyen op: {op}")
        except (KeyError, ValueError, TypeError) as e:
            return {"ok": False, "error": str(e)}
        return {"ok": True}

    async def serve(self, host: str = "127.0.0.1", port: int = 15000) -> asyncio.Server:
        async def on_conn(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            try:
                while line := await reader.readline():
                    try:
                        cmd = json.loads(line)
                    except json.JSONDecodeError as e:
                        resp: dict[str, Any] = {"ok": False, "error": f"json: {e}"}
                    else:
                        resp = await self.handle(cmd)
                    writer.write((json.dumps(resp) + "\n").encode())
                    await writer.drain()
            finally:
                writer.close()

        return await asyncio.start_server(on_conn, host, port)


async def send_command(cmd: dict[str, Any], host: str = "127.0.0.1", port: int = 15000) -> dict[str, Any]:
    reader, writer = await asyncio.open_connection(host, port)
    try:
        writer.write((json.dumps(cmd) + "\n").encode())
        await writer.drain()
        resp: dict[str, Any] = json.loads(await reader.readline())
        return resp
    finally:
        writer.close()
