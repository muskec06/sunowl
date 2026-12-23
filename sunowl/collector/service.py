"""Collector: one worker + poller per gateway (gateways in parallel), shared reading channel."""

from __future__ import annotations

import asyncio

from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker, TransportFactory, default_transport
from sunowl.core.models import Fleet
from sunowl.drivers.profile import Profile, line_interval_s


class Collector:
    def __init__(
        self,
        fleet: Fleet,
        profiles: dict[str, Profile],
        *,
        queue_size: int = 10_000,
        transport_factory: TransportFactory = default_transport,
    ) -> None:
        self.fleet = fleet
        self.readings: asyncio.Queue[Reading] = asyncio.Queue(maxsize=queue_size)
        self.workers: dict[str, GatewayWorker] = {}
        self.pollers: dict[str, GatewayPoller] = {}
        for site in fleet.sites:
            for gw in site.gateways:
                w = GatewayWorker(
                    gw,
                    transport_factory=transport_factory,
                    min_delay_s=line_interval_s(profiles, (d.profile for d in gw.devices if d.enabled)),
                )
                self.workers[gw.code] = w
                self.pollers[gw.code] = GatewayPoller(gw, w, profiles, self.readings, fleet.polling)

    def start(self) -> None:
        for w in self.workers.values():
            w.start()
        for p in self.pollers.values():
            p.start()

    async def stop(self) -> None:
        for p in self.pollers.values():
            await p.stop()
        for w in self.workers.values():
            await w.stop()
