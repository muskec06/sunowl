"""Read-only field probe (faz-10/01a): poll a site a few rounds with writes locked, check that decoded values are
physically plausible (word order, scale, register map), measure line latency and suggest polling periods.

Nothing here writes: every gateway is forced to ``writes=False`` before a worker exists, so the driver refuses any
write before it reaches the line (D-090). The report names gateways by code only, never by host.
"""

from __future__ import annotations

import asyncio
import math
import statistics
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from sunowl.collector.poller import GatewayPoller, Reading
from sunowl.collector.worker import GatewayWorker, TransportFactory, default_transport
from sunowl.core.models import Device, Fleet, Gateway, Site
from sunowl.drivers.codec import Value
from sunowl.drivers.profile import Group, Profile, line_interval_s

Level = Literal["ok", "warn", "fail"]
ROUND_ORDER = (Group.STATIC, Group.SLOW, Group.FAST, Group.OPTIONAL)
HEADROOM = 1.3  # suggested period = measured round x this, rounded up
WORD_ORDER_HINT = "word order / ölçek / adres hatası olabilir"


def read_only(fleet: Fleet) -> Fleet:
    """The same fleet with every site and gateway write-locked (collector --read-only, probe)."""
    sites: list[Site] = []
    for s in fleet.sites:
        gws = tuple(g.model_copy(update={"writes": False}) for g in s.gateways)
        sites.append(s.model_copy(update={"writes": False, "gateways": gws}))
    return fleet.model_copy(update={"sites": tuple(sites)})


@dataclass(frozen=True)
class Finding:
    device: str
    level: Level
    message: str


def _range(name: str, nominal_w: float) -> tuple[float, float] | None:
    """Plausible SI range of a point by naming convention; None = not checked."""
    if name.startswith("ac_voltage") or name.startswith("grid_voltage"):
        return 150.0, 460.0  # phase or line voltage
    if name.endswith("_voltage_v"):
        return 0.0, 1500.0  # DC / string voltage
    if name == "frequency_hz":
        return 45.0, 65.0
    if name == "cos_phi":
        return -1.0, 1.0
    if name.startswith("temp_") and name.endswith("_c"):
        return -40.0, 120.0
    if name == "ac_power_w" and nominal_w > 0:
        return -0.1 * nominal_w, 1.3 * nominal_w
    if name.endswith("_power_w") and nominal_w > 0:
        return -0.1 * nominal_w, 1.5 * nominal_w
    if name.endswith("_current_a"):
        return -5.0, 2000.0
    if name.endswith("_wh"):
        return 0.0, 1e13  # 10 TWh: anything above is a swapped or mis-scaled float
    if name == "iso_resistance_mohm":
        return 0.0, 1e5
    if name == "irradiance_w_m2":
        return -10.0, 1600.0
    return None


def check_values(device: Device, values: dict[str, Value]) -> list[Finding]:
    """Plausibility of one device's decoded values (any group)."""
    out: list[Finding] = []
    nominal = device.nominal_kw * 1000
    for name, v in sorted(values.items()):
        if not isinstance(v, int | float) or isinstance(v, bool):
            continue
        x = float(v)
        if not math.isfinite(x):
            out.append(Finding(device.name, "fail", f"{name} = {x} (NaN/sonsuz) — {WORD_ORDER_HINT}"))
            continue
        rng = _range(name, nominal)
        if rng is None:
            continue
        lo, hi = rng
        if not lo <= x <= hi:
            out.append(Finding(device.name, "fail", f"{name} = {x:.6g}, beklenen {lo:g}…{hi:g} — {WORD_ORDER_HINT}"))
        elif x != 0 and abs(x) < 1e-6:
            out.append(Finding(device.name, "warn", f"{name} = {x:.3g} (çok küçük float) — {WORD_ORDER_HINT}"))
    addr = values.get("slave_address")
    if isinstance(addr, int) and not isinstance(addr, bool) and addr != device.slave_id:
        out.append(Finding(device.name, "fail", f"cihazın bildirdiği adres {addr}, fleet.yaml'da {device.slave_id}"))
    return out


def check_counters(device: Device, series: Iterable[dict[str, Value]]) -> list[Finding]:
    """Energy totals must not go backwards between rounds."""
    last: float | None = None
    for vals in series:
        v = vals.get("energy_total_wh")
        if isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(float(v)):
            if last is not None and float(v) < last - 1e-6:
                return [Finding(device.name, "fail", f"energy_total_wh geriye gitti: {last:.6g} → {float(v):.6g}")]
            last = float(v)
    return []


@dataclass
class DeviceResult:
    device: Device
    readings: list[Reading] = field(default_factory=lambda: list[Reading]())

    @property
    def errors(self) -> list[str]:
        return [e for r in self.readings for e in r.errors]

    @property
    def merged(self) -> dict[str, Value]:
        out: dict[str, Value] = {}
        for r in self.readings:
            out.update(r.values)
        return out

    @property
    def answered(self) -> bool:
        return any(r.values for r in self.readings)


@dataclass
class GatewayResult:
    gateway: Gateway
    rounds: dict[Group, list[float]] = field(default_factory=lambda: dict[Group, list[float]]())
    latencies_s: list[float] = field(default_factory=lambda: list[float]())
    requests: int = 0
    errors: int = 0
    devices: dict[int, DeviceResult] = field(default_factory=lambda: dict[int, DeviceResult]())

    def p(self, q: float) -> float | None:
        if not self.latencies_s:
            return None
        xs = sorted(self.latencies_s)
        return xs[min(len(xs) - 1, int(q * len(xs)))]

    def suggested_period(self, group: Group) -> float | None:
        r = self.rounds.get(group)
        if not r:
            return None
        return float(math.ceil(max(r) * HEADROOM))


@dataclass
class ProbeReport:
    site: str
    started: datetime
    finished: datetime
    gateways: list[GatewayResult]

    def findings(self) -> list[Finding]:
        out: list[Finding] = []
        for g in self.gateways:
            for d in g.devices.values():
                if not d.answered:
                    out.append(Finding(d.device.name, "fail", "yanıt yok: " + "; ".join(d.errors[:2])))
                    continue
                if d.errors:
                    out.append(Finding(d.device.name, "warn", f"{len(d.errors)} blok hatası: {d.errors[0]}"))
                out += check_values(d.device, d.merged)
                out += check_counters(d.device, (r.values for r in d.readings))
        return out

    @property
    def ok(self) -> bool:
        return not any(f.level == "fail" for f in self.findings())

    def to_markdown(self) -> str:
        fs = self.findings()
        lines = [
            f"# Salt okuma sondası — {self.site}",
            "",
            f"- Zaman (UTC): {self.started:%Y-%m-%d %H:%M:%S} → {self.finished:%H:%M:%S}",
            f"- Sonuç: **{'GEÇTİ' if self.ok else 'SORUN VAR'}** "
            f"({sum(f.level == 'fail' for f in fs)} hata, {sum(f.level == 'warn' for f in fs)} uyarı)",
            "- Yazma: kilitli (writes=false); bu sonda hiçbir register yazmadı.",
            "",
            "## Gateway'ler",
            "| Gateway | Cihaz (yanıt/toplam) | İstek | Hata | Gecikme p50 / p95 (ms) | Tur fast / slow / static (s) "
            "| Önerilen fast_s / slow_s |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for g in self.gateways:
            ans = sum(d.answered for d in g.devices.values())

            def ms(v: float | None) -> str:
                return "—" if v is None else f"{v * 1000:.0f}"

            def rnd(gr: Group, g: GatewayResult = g) -> str:
                r = g.rounds.get(gr)
                return "—" if not r else f"{statistics.median(r):.1f}"

            def sug(gr: Group, g: GatewayResult = g) -> str:
                v = g.suggested_period(gr)
                return "—" if v is None else f"{v:g}"

            lines.append(
                f"| {g.gateway.code} | {ans}/{len(g.devices)} | {g.requests} | {g.errors} | "
                f"{ms(g.p(0.5))} / {ms(g.p(0.95))} | {rnd(Group.FAST)} / {rnd(Group.SLOW)} / {rnd(Group.STATIC)} | "
                f"{sug(Group.FAST)} / {sug(Group.SLOW)} |"
            )
        lines += ["", "## Cihazlar", "| Cihaz | Slave | Model / seri | AC güç (W) | Enerji toplam (kWh) | Durum |"]
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for g in self.gateways:
            for d in g.devices.values():
                v = d.merged
                ident = " / ".join(str(v[k]) for k in ("model_code", "serial_number") if v.get(k) not in (None, ""))
                p, e = v.get("ac_power_w"), v.get("energy_total_wh")
                pw = f"{float(p):.0f}" if isinstance(p, int | float) else "—"
                en = f"{float(e) / 1000:.1f}" if isinstance(e, int | float) else "—"
                lines.append(
                    f"| {d.device.name} | {d.device.slave_id} | {ident or '—'} | {pw} | {en} | {v.get('state', '—')} |"
                )
        lines += ["", "## Bulgular"]
        lines += [f"- {f.level.upper()} {f.device}: {f.message}" for f in fs] or ["- Yok"]
        return "\n".join(lines) + "\n"


async def probe_site(
    fleet: Fleet,
    site_code: str,
    profiles: dict[str, Profile],
    *,
    rounds: int = 3,
    pause_s: float = 2.0,
    transport_factory: TransportFactory = default_transport,
) -> ProbeReport:
    """Poll every gateway of the site (in parallel, one line each) ``rounds`` times per group, read-only."""
    fleet = read_only(fleet)
    site = next((s for s in fleet.sites if s.code == site_code), None)
    if site is None:
        raise LookupError(f"saha yok: {site_code}")
    started = datetime.now(UTC)

    async def one(gw: Gateway) -> GatewayResult:
        res = GatewayResult(gw, devices={d.slave_id: DeviceResult(d) for d in gw.devices if d.enabled})
        out: asyncio.Queue[Reading] = asyncio.Queue()
        w = GatewayWorker(
            gw,
            transport_factory=transport_factory,
            min_delay_s=line_interval_s(profiles, (d.profile for d in gw.devices if d.enabled)),
        )
        w.start()
        p = GatewayPoller(gw, w, profiles, out, fleet.polling)
        try:
            for i in range(rounds):
                for group in ROUND_ORDER:
                    st = await p.run_round(group)
                    if st.requests:
                        res.rounds.setdefault(group, []).append(st.duration_s)
                    res.requests += st.requests
                    res.errors += st.errors
                if i < rounds - 1:
                    await asyncio.sleep(pause_s)
            res.latencies_s = list(w.stats.latencies_s)
        finally:
            await w.stop()
        while not out.empty():
            r = out.get_nowait()
            slave = int(r.device_id.rsplit("/", 1)[1])
            if slave in res.devices:
                res.devices[slave].readings.append(r)
        return res

    results = await asyncio.gather(*(one(g) for g in site.gateways))
    return ProbeReport(site.code, started, datetime.now(UTC), list(results))
