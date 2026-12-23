"""Alarm engine: device values + comm events -> alarm open/clear changes (Faz 5/01).

Pure and time-injected (no I/O): the collector feeds readings and comm events, calls
``evaluate(now)`` periodically and hands the changes to the store.

Sources: device alarm code and fault states (from the profile's ``alarms`` table), communication
loss, under-performance against the site peer median while the sun is up, low isolation
resistance and high temperature. A condition must hold ``*_for_s`` to open and be gone
``clear_s`` to close. At night only gateway alarms are raised.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Literal

from sunowl.collector.health import CommEvent
from sunowl.collector.poller import Reading
from sunowl.core.models import AlarmPolicy, Fleet
from sunowl.core.sun import solar_elevation_deg
from sunowl.drivers.codec import Value
from sunowl.drivers.profile import Profile, Severity

ChangeKind = Literal["open", "clear"]
SEEN_A = 0.5  # a string that once carried this much current is connected (unused board inputs stay 0)


@dataclass(frozen=True)
class AlarmKey:
    site: str  # site code
    source: str  # "GW/slave" for devices, gateway code for gateway alarms
    code: str  # e.g. "alarm:38", "warning:208", "state:9", "comm_lost", "iso_low", "temp_high", "gateway_down"


@dataclass(frozen=True)
class Condition:
    severity: Severity
    message: str
    for_s: float
    data: dict[str, Value] = field(default_factory=dict[str, Value])


@dataclass(frozen=True)
class Change:
    kind: ChangeKind
    key: AlarmKey
    ts: datetime
    severity: Severity = "info"
    message: str = ""
    data: Mapping[str, Value] = field(default_factory=dict[str, Value])


@dataclass
class _Dev:
    site: str
    gateway: str
    name: str
    nominal_w: float
    profile: Profile
    values: dict[str, Value] = field(default_factory=dict[str, Value])
    offline: bool = False
    strings_seen: set[str] = field(default_factory=set[str])  # strings that ever carried current (= connected)


@dataclass
class _Track:
    since: datetime | None = None  # condition true since
    gone: datetime | None = None  # condition false since (while open)
    open: bool = False


def _num(v: Value | None) -> float | None:
    return float(v) if isinstance(v, int | float) and not isinstance(v, bool) else None


class AlarmEngine:
    def __init__(self, fleet: Fleet, profiles: Mapping[str, Profile], policy: AlarmPolicy | None = None) -> None:
        self.policy = policy or fleet.alarms
        self.sites = {s.code: s for s in fleet.sites}
        self.devs: dict[str, _Dev] = {}
        self.gw_site: dict[str, str] = {}
        self.gw_down: set[str] = set()
        for s in fleet.sites:
            for g in s.gateways:
                self.gw_site[g.code] = s.code
                for d in g.devices:
                    if d.enabled and d.profile in profiles:
                        self.devs[f"{g.code}/{d.slave_id}"] = _Dev(
                            s.code, g.code, d.name, d.nominal_kw * 1000, profiles[d.profile]
                        )
        self._tracks: dict[AlarmKey, _Track] = {}

    # ---- inputs ------------------------------------------------------------------------------
    def observe(self, reading: Reading) -> None:
        d = self.devs.get(reading.device_id)
        if d is not None and reading.values:
            d.values.update(reading.values)
            d.offline = False
            for s, point in d.profile.strings.currents.items():
                i = _num(reading.values.get(point))
                if i is not None and i >= SEEN_A:
                    d.strings_seen.add(s)

    def comm_event(self, ev: CommEvent) -> None:
        if ev.code == "gateway_down":
            self.gw_down.add(ev.gateway)
        elif ev.code == "gateway_up":
            self.gw_down.discard(ev.gateway)
        elif ev.slave is not None and (d := self.devs.get(f"{ev.gateway}/{ev.slave}")) is not None:
            d.offline = ev.code == "device_offline"

    def restore(self, keys: Iterable[AlarmKey]) -> None:
        """Alarms already open in the database (after a restart): they close normally when gone."""
        for k in keys:
            self._tracks[k] = _Track(open=True)

    # ---- evaluation --------------------------------------------------------------------------
    def is_night(self, site: str, now: datetime) -> bool:
        s = self.sites[site]
        if s.lat is not None and s.lon is not None:
            return solar_elevation_deg(now, s.lat, s.lon) < self.policy.night_elevation_deg
        # no location: night when no online inverter of the site produces anything
        powers = [
            _num(d.values.get("ac_power_w"))
            for d in self.devs.values()
            if d.site == site and not d.offline and d.profile.meta.kind == "inverter"
        ]
        return not any(p and p > 0 for p in powers)

    def conditions(self, now: datetime) -> dict[AlarmKey, Condition]:
        p = self.policy
        out: dict[AlarmKey, Condition] = {}
        for gw in self.gw_down:
            out[AlarmKey(self.gw_site.get(gw, "?"), gw, "gateway_down")] = Condition(
                "critical", f"{gw}: gateway bağlantısı yok", p.comm_for_s
            )
        night = {s: self.is_night(s, now) for s in self.sites}
        ratios: dict[str, list[float]] = {}
        for d in self.devs.values():
            ac = _num(d.values.get("ac_power_w"))
            if not d.offline and ac is not None and d.gateway not in self.gw_down and d.profile.meta.kind == "inverter":
                ratios.setdefault(d.site, []).append(ac / d.nominal_w)
        median = {s: statistics.median(v) for s, v in ratios.items() if v}
        for ref, d in self.devs.items():
            if night[d.site] or d.gateway in self.gw_down:
                continue
            k = partial(AlarmKey, d.site, ref)
            if d.offline:
                out[k("comm_lost")] = Condition("warning", f"{d.name}: haberleşme yok", p.comm_for_s)
                continue
            a = d.profile.alarms
            code = _num(d.values.get(a.point)) if a.point else None
            if code is not None and int(code) not in a.normal and int(code) not in a.night:
                c = int(code)
                label = d.profile.enum_label(a.point, c, "tr") if a.point else None
                out[k(f"alarm:{c}")] = Condition(a.severity(c), f"{d.name}: {label or c}", p.code_for_s, {"code": c})
            has_code = k(f"alarm:{int(code)}") in out if code is not None else False
            for name, c in a.active_bits(d.values):
                label = d.profile.enum_label(name, c, "tr") or (
                    d.profile.enum_label(a.point, c, "tr") if a.point else None
                )
                sev = a.severity(c)
                out[k(f"alarm:{c}")] = Condition(sev, f"{d.name}: {label or c}", p.code_for_s, {"code": c})
                has_code = has_code or sev == "critical"  # a warning bit does not explain lost power
            warn = _num(d.values.get(a.warning_point)) if a.warning_point else None
            if a.warning_point and warn:
                c = int(warn)
                label = d.profile.enum_label(a.warning_point, c, "tr")
                out[k(f"warning:{c}")] = Condition("warning", f"{d.name}: {label or c}", p.code_for_s, {"code": c})
            st = _num(d.values.get(a.state_point)) if a.state_point else None
            # Root cause first: a device alarm code already explains its fault state and lost power.
            if st is not None and int(st) in a.fault_states and not has_code:
                label = d.profile.enum_label(a.state_point, int(st), "tr") if a.state_point else None
                out[k(f"state:{int(st)}")] = Condition(
                    "critical", f"{d.name}: {label or int(st)}", p.code_for_s, {"state": int(st)}
                )
            iso = _num(d.values.get("iso_resistance_mohm"))
            if iso is not None and iso < p.iso_min_mohm:
                out[k("iso_low")] = Condition(
                    "critical", f"{d.name}: izolasyon direnci düşük ({iso:.2f} MΩ)", p.iso_for_s, {"iso_mohm": iso}
                )
            temp = _num(d.values.get("temp_inverter_c"))
            if temp is not None and temp > p.temp_max_c:
                out[k("temp_high")] = Condition(
                    "warning", f"{d.name}: sıcaklık yüksek ({temp:.1f} °C)", p.temp_for_s, {"temp_c": temp}
                )
            string_alarm = self._strings(d, k, out)
            ac = _num(d.values.get("ac_power_w"))
            med = median.get(d.site)
            # an open or weak string already explains the device's lower power
            faulted = has_code or (st is not None and int(st) in a.fault_states) or string_alarm
            inverter = d.profile.meta.kind == "inverter"
            if (
                inverter
                and not faulted
                and ac is not None
                and med is not None
                and med * 100 >= p.underperf_min_median_pct
            ):
                ratio = ac / d.nominal_w
                if ratio < med * p.underperf_pct / 100:
                    out[k("underperf")] = Condition(
                        "warning",
                        f"{d.name}: düşük performans (%{ratio * 100:.0f}, saha medyanı %{med * 100:.0f})",
                        p.underperf_for_s,
                        {"ratio_pct": round(ratio * 100, 1), "median_pct": round(med * 100, 1)},
                    )
        return out

    def _strings(self, d: _Dev, k: Callable[[str], AlarmKey], out: dict[AlarmKey, Condition]) -> bool:
        """Fuse board: string current vs the median of the connected strings of the same MPPT; status words."""
        p = self.policy
        sp = d.profile.strings
        found = False
        for word in sp.status_points:
            v = _num(d.values.get(word))
            if v is not None and int(v) != 0:
                out[k(f"fuse_board:{word}")] = Condition(
                    "warning", f"{d.name}: string kartı durum biti ({word}={int(v)})", p.code_for_s, {"value": int(v)}
                )
                found = True
        by_mppt: dict[str, list[tuple[str, float]]] = {}
        for s, point in sp.currents.items():
            i = _num(d.values.get(point))
            if i is not None and s in d.strings_seen:
                by_mppt.setdefault(sp.mppt(s), []).append((s, i))
        for group in by_mppt.values():
            if len(group) < 2:
                continue
            med = statistics.median(i for _, i in group)
            if med < p.string_min_a:
                continue
            for s, i in group:
                pct = i / med * 100
                if pct < p.string_open_pct:
                    out[k(f"string_open:{s}")] = Condition(
                        "critical",
                        f"{d.name}: string {s} akım yok ({i:.1f} A, MPPT medyanı {med:.1f} A) — sigorta/kablo",
                        p.string_for_s,
                        {"string": s, "current_a": round(i, 2), "median_a": round(med, 2)},
                    )
                    found = True
                elif pct < p.string_low_pct:
                    out[k(f"string_low:{s}")] = Condition(
                        "warning",
                        f"{d.name}: string {s} düşük (%{pct:.0f}, {i:.1f} A / {med:.1f} A)",
                        p.string_for_s,
                        {"string": s, "current_a": round(i, 2), "median_a": round(med, 2)},
                    )
                    found = True
        return found

    def evaluate(self, now: datetime) -> list[Change]:
        conds = self.conditions(now)
        changes: list[Change] = []
        for key, c in conds.items():
            t = self._tracks.setdefault(key, _Track())
            t.gone = None
            if t.since is None:
                t.since = now
            if not t.open and (now - t.since).total_seconds() >= c.for_s:
                t.open = True
                changes.append(Change("open", key, now, c.severity, c.message, c.data))
        for key, t in list(self._tracks.items()):
            if key in conds:
                continue
            t.since = None
            if not t.open:
                del self._tracks[key]
                continue
            if t.gone is None:
                t.gone = now
            if (now - t.gone).total_seconds() >= self.policy.clear_s:
                del self._tracks[key]
                changes.append(Change("clear", key, now))
        return changes

    @property
    def open_keys(self) -> set[AlarmKey]:
        return {k for k, t in self._tracks.items() if t.open}
