"""Simulated fleet: one SimGateway per gateway in a fleet config, devices from profiles."""

from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path
from typing import Any

from sunowl.core.models import Fleet
from sunowl.drivers.profile import Profile, load_profiles
from sunowl.sim.clock import Clock
from sunowl.sim.device import SimInverter, SimMeter, SimSensor, stable_seed
from sunowl.sim.gateway import SimGateway
from sunowl.sim.physics import CloudModel, Location

log = logging.getLogger(__name__)


_KIND: dict[str, type[SimInverter]] = {"inverter": SimInverter, "meter": SimMeter, "weather": SimSensor}


class SimFleet:
    def __init__(
        self,
        fleet: Fleet,
        clock: Clock,
        *,
        seed: int = 1,
        delay_ms: float = 40.0,
        profiles: dict[str, Profile] | None = None,
    ) -> None:
        self.fleet = fleet
        self.clock = clock
        profiles = profiles or load_profiles()
        start = clock.now()
        self.gateways: dict[str, SimGateway] = {}
        self.ports: dict[str, tuple[str, int]] = {}
        for i, site in enumerate(fleet.sites):
            clouds = CloudModel(stable_seed(seed, site.code))
            loc = (
                Location(lat=site.lat, lon=site.lon)
                if site.lat is not None and site.lon is not None
                else Location(lat=38.4 + 0.05 * i, lon=27.1 + 0.1 * i)
            )
            site_devs: list[SimInverter] = []
            for gw in site.gateways:
                devs = {
                    d.slave_id: _KIND[profiles[d.profile].meta.kind](
                        profiles[d.profile],
                        d.slave_id,
                        d.nominal_kw * 1000 or 1000.0,
                        clouds,
                        start,
                        name=d.name,
                        loc=loc,
                        tz=site.tz,
                        seed=seed,
                    )
                    for d in gw.devices
                    if d.enabled
                }
                self.gateways[gw.code] = SimGateway(gw.code, devs, clock, delay_ms=delay_ms)
                site_devs += devs.values()
                self.ports[gw.code] = (gw.host, gw.port)
            inverters = [d for d in site_devs if type(d) is SimInverter]
            for m in site_devs:
                if isinstance(m, SimMeter):
                    m.siblings = inverters
                    m.update(start)

    async def start(self, port_override: int | None = None) -> dict[str, int]:
        """Start all gateway servers. ``port_override=0`` binds ephemeral ports (tests)."""
        bound: dict[str, int] = {}
        for code, gw in self.gateways.items():
            host, port = self.ports[code]
            bound[code] = await gw.start(host, port if port_override is None else port_override)
        return bound

    async def stop(self) -> None:
        for gw in self.gateways.values():
            await gw.stop()

    def truth(self) -> dict[str, Any]:
        """Ground-truth values per gateway/slave at the current sim time."""
        now = self.clock.now()
        out: dict[str, Any] = {"t": now.isoformat(), "gateways": {}}
        for code, gw in self.gateways.items():
            g: dict[str, Any] = {}
            for slave, dev in gw.devices.items():
                dev.update(now)
                g[str(slave)] = dev.truth
            out["gateways"][code] = g
        return out

    async def write_truth(self, path: Path, every_s: float) -> None:
        """Append truth snapshots as JSON lines every ``every_s`` real seconds."""
        path.parent.mkdir(parents=True, exist_ok=True)
        while True:
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(self.truth()) + "\n")
            await asyncio.sleep(every_s)
