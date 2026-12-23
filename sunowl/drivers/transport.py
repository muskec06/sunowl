"""Thin, typed adapter over the pymodbus async client (TCP or RTU-over-TCP).

Only this module and the simulator speak raw Modbus. Raises:
- ``TransportError`` for connection loss / timeout (no answer),
- ``ModbusException`` for an exception response from the device or gateway.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import Any, Protocol, cast

from pymodbus import FramerType
from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ConnectionException, ModbusIOException
from pymodbus.pdu import ExceptionResponse, ModbusPDU

GATEWAY_NO_RESPONSE = 0x0B
GATEWAY_PATH_UNAVAILABLE = 0x0A


BROADCAST = 0  # Modbus broadcast unit id: every slave applies the write, none answers


class TransportError(Exception):
    """No answer: connection lost, refused or request timed out."""


class ModbusException(Exception):
    def __init__(self, code: int, fc: int) -> None:
        super().__init__(f"modbus exception {code:#04x} (fc {fc})")
        self.code = code
        self.fc = fc

    @property
    def no_response(self) -> bool:
        """Gateway reports the target slave did not answer."""
        return self.code in (GATEWAY_NO_RESPONSE, GATEWAY_PATH_UNAVAILABLE)


class Transport(Protocol):
    @property
    def connected(self) -> bool: ...
    async def connect(self) -> bool: ...
    def close(self) -> None: ...
    async def read(self, slave: int, fc: int, address: int, count: int) -> list[int]: ...
    async def write(self, slave: int, address: int, values: list[int], fc: int = 6) -> None: ...


class PymodbusTransport:
    def __init__(self, host: str, port: int, *, timeout_s: float, rtu_over_tcp: bool = False) -> None:
        self.timeout_s = timeout_s
        self._client = AsyncModbusTcpClient(
            host,
            port=port,
            framer=FramerType.RTU if rtu_over_tcp else FramerType.SOCKET,
            timeout=timeout_s,
            retries=0,
            reconnect_delay=0,  # reconnection is handled by the gateway worker
        )

    @property
    def connected(self) -> bool:
        return bool(self._client.connected)

    async def connect(self) -> bool:
        try:
            return bool(await asyncio.wait_for(self._client.connect(), self.timeout_s * 2))
        except (TimeoutError, OSError, ConnectionException):
            return False

    def close(self) -> None:
        self._client.close()

    async def _call(self, fc: int, coro: Awaitable[Any]) -> ModbusPDU | None:
        try:
            rr = cast(ModbusPDU | None, await asyncio.wait_for(coro, self.timeout_s * 1.5))
        except (TimeoutError, ConnectionException, ModbusIOException, OSError) as e:
            raise TransportError(str(e) or type(e).__name__) from None
        if rr is None:  # broadcast: no response expected
            return None
        if isinstance(rr, ExceptionResponse):
            raise ModbusException(int(rr.exception_code), fc)
        if rr.isError():
            raise TransportError(f"error response: {rr}")
        return rr

    async def read(self, slave: int, fc: int, address: int, count: int) -> list[int]:
        if fc == 4:
            coro = self._client.read_input_registers(address, count=count, device_id=slave)
        elif fc == 3:
            coro = self._client.read_holding_registers(address, count=count, device_id=slave)
        else:
            raise ValueError(f"unsupported read fc {fc}")
        rr = await self._call(fc, coro)
        if rr is None:
            raise TransportError("no response")
        regs: list[int] = list(rr.registers)
        if len(regs) != count:
            raise TransportError(f"short read: {len(regs)}/{count}")
        return regs

    async def write(self, slave: int, address: int, values: list[int], fc: int = 6) -> None:
        """Write holding registers; ``slave == 0`` is a broadcast (no reply is awaited).

        FC06 for one register unless the profile step asks for FC16, FC16 for more."""
        nr = slave == BROADCAST
        if len(values) == 1 and fc != 16:
            await self._call(
                6, self._client.write_register(address, values[0], device_id=slave, no_response_expected=nr)
            )
        else:
            await self._call(
                16, self._client.write_registers(address, values, device_id=slave, no_response_expected=nr)
            )
