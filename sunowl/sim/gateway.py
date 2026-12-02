"""Minimal asyncio Modbus TCP server emulating a TCP->RTU gateway with an RS-485 line behind it.

Supports FC03/FC04 reads and FC06/FC16 writes. One request at a time per gateway (shared
lock across connections), a configurable per-request line delay, broadcast writes (unit 0,
no response) and gateway "no response" (exception 0x0B) for absent slaves.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import struct
from dataclasses import dataclass, field

from sunowl.sim.clock import Clock
from sunowl.sim.device import SimInverter

log = logging.getLogger(__name__)

ILLEGAL_FUNCTION = 0x01
ILLEGAL_VALUE = 0x03
DEVICE_BUSY = 0x06
GATEWAY_NO_RESPONSE = 0x0B


@dataclass
class GatewayStats:
    requests: int = 0
    exceptions: int = 0
    max_concurrent: int = 0
    _active: int = field(default=0, repr=False)


class SimGateway:
    def __init__(
        self,
        code: str,
        devices: dict[int, SimInverter],
        clock: Clock,
        *,
        delay_ms: float = 40.0,
        absent_timeout_ms: float = 300.0,
    ) -> None:
        self.code = code
        self.devices = devices
        self.clock = clock
        self.delay_s = delay_ms / 1000
        self.absent_timeout_s = absent_timeout_ms / 1000
        self.stats = GatewayStats()
        self._line = asyncio.Lock()
        self._server: asyncio.Server | None = None
        self._conns: set[asyncio.StreamWriter] = set()

    # ---- lifecycle -------------------------------------------------------
    async def start(self, host: str, port: int) -> int:
        self._server = await asyncio.start_server(self._handle_conn, host, port, reuse_address=True)
        sock_port: int = self._server.sockets[0].getsockname()[1]
        self.bound = (host, sock_port)
        return sock_port

    @property
    def running(self) -> bool:
        return self._server is not None

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            for w in list(self._conns):
                w.close()
            with contextlib.suppress(Exception):
                await self._server.wait_closed()
            self._server = None

    # ---- protocol --------------------------------------------------------
    async def _handle_conn(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        self._conns.add(writer)
        try:
            while True:
                header = await reader.readexactly(7)
                tid, pid, length, unit = struct.unpack(">HHHB", header)
                if length < 2 or length > 254:
                    break
                pdu = await reader.readexactly(length - 1)
                if pid != 0:
                    continue
                resp = await self._on_request(unit, pdu)
                if resp is not None:
                    writer.write(struct.pack(">HHHB", tid, 0, len(resp) + 1, unit) + resp)
                    await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._conns.discard(writer)
            writer.close()

    async def _on_request(self, unit: int, pdu: bytes) -> bytes | None:
        async with self._line:  # RS-485: one request on the line at a time
            st = self.stats
            st._active += 1
            st.max_concurrent = max(st.max_concurrent, st._active)
            st.requests += 1
            try:
                await asyncio.sleep(self.delay_s)
                dev = self.devices.get(unit)
                if unit != 0 and (dev is None or dev.unresponsive):
                    return await self._absent(pdu)
                if dev is not None and dev.busy:
                    return self._exc(pdu[0], DEVICE_BUSY)
                return self._dispatch(unit, pdu)
            finally:
                st._active -= 1

    async def _absent(self, pdu: bytes) -> bytes:
        await asyncio.sleep(self.absent_timeout_s)
        return self._exc(pdu[0], GATEWAY_NO_RESPONSE)

    def _exc(self, fc: int, code: int) -> bytes:
        self.stats.exceptions += 1
        return bytes([fc | 0x80, code])

    def _dispatch(self, unit: int, pdu: bytes) -> bytes | None:
        fc = pdu[0]
        now = self.clock.now()
        try:
            if fc in (3, 4):
                if unit == 0:
                    return None
                addr, count = struct.unpack(">HH", pdu[1:5])
                if not 1 <= count <= 125:
                    return self._exc(fc, ILLEGAL_VALUE)
                res = self.devices[unit].read(fc, addr, count, now)
                if isinstance(res, int):
                    return self._exc(fc, res)
                return bytes([fc, 2 * count]) + struct.pack(f">{count}H", *res)
            if fc == 6:
                addr, value = struct.unpack(">HH", pdu[1:5])
                return self._write(unit, fc, addr, [value], pdu[:5])
            if fc == 16:
                addr, qty, nbytes = struct.unpack(">HHB", pdu[1:6])
                if not 1 <= qty <= 123 or nbytes != 2 * qty or len(pdu) < 6 + nbytes:
                    return self._exc(fc, ILLEGAL_VALUE)
                values = list(struct.unpack(f">{qty}H", pdu[6 : 6 + nbytes]))
                return self._write(unit, fc, addr, values, pdu[:5])
        except struct.error:
            return self._exc(fc, ILLEGAL_VALUE)
        return self._exc(fc, ILLEGAL_FUNCTION)

    def _write(self, unit: int, fc: int, addr: int, values: list[int], echo: bytes) -> bytes | None:
        now = self.clock.now()
        if unit == 0:  # broadcast: apply to all, never answer
            for dev in self.devices.values():
                if not dev.unresponsive:
                    dev.write(addr, values, now)
            return None
        err = self.devices[unit].write(addr, values, now)
        return self._exc(fc, err) if err is not None else echo
