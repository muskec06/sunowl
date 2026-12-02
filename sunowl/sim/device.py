"""Simulated device: register maps generated from a profile + PV physics."""

from __future__ import annotations

import random
import zlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sunowl.drivers.codec import Value, encode_point
from sunowl.drivers.profile import Condition, Point, PointType, Profile
from sunowl.sim.physics import CloudModel, Location, ambient_temp_c, poa_irradiance

ILLEGAL_ADDRESS = 0x02
MAX_STEP_S = 60.0


def stable_seed(*parts: object) -> int:
    return zlib.crc32("|".join(str(p) for p in parts).encode())


class SimInverter:
    """One simulated inverter behind a gateway. Registers keyed by protocol (0-based) address."""

    def __init__(
        self,
        profile: Profile,
        slave_id: int,
        nominal_w: float,
        clouds: CloudModel,
        start: datetime,
        *,
        name: str = "",
        loc: Location | None = None,
        tz: str = "Europe/Istanbul",
        seed: int = 0,
    ) -> None:
        self.profile = profile
        self.slave_id = slave_id
        self.name = name or f"slave{slave_id}"
        self.nominal_w = nominal_w
        self.clouds = clouds
        self.loc = loc or Location()
        self.tz = ZoneInfo(tz)
        rng = random.Random(stable_seed(seed, name, slave_id))
        self.perf = rng.uniform(0.97, 1.03)  # module/soiling spread
        self.dc_ratio = rng.uniform(1.05, 1.2)  # DC/AC oversizing
        self.dc_split = rng.uniform(0.47, 0.53)
        self.vmp = rng.uniform(600, 660)
        self.iso = rng.uniform(8, 20)
        self.limit_pct = 100.0
        self.condition: Condition = "running"
        self.energy_total_wh = rng.uniform(50e6, 150e6)
        self.energy_partial_wh = rng.uniform(0, 5e6)
        self.energy_day_wh = 0.0
        self.energy_week_wh = rng.uniform(0, 1e6)
        self.energy_month_wh = rng.uniform(0, 3e6)
        self.energy_year_wh = rng.uniform(0, 30e6)
        self.start = start
        self.last: datetime = start
        self.truth: dict[str, Value] = {}
        self.regs: dict[int, dict[int, int]] = {3: {}, 4: {}}
        self._init_registers()
        self.update(start)

    # ---- registers -------------------------------------------------------
    def _put(self, p: Point, value: Value) -> None:
        fc = self.profile.fc_of(p)
        base = self.profile.protocol_address(p.address)
        for i, r in enumerate(encode_point(p, value, self.profile.word_order_of(p))):
            self.regs[fc][base + i] = r

    def _init_registers(self) -> None:
        prof = self.profile
        for b in prof.blocks:
            fc = prof.fc_of(b)
            for a in range(b.start, b.end):
                self.regs[fc].setdefault(prof.protocol_address(a), 0)
        for p in prof.points:
            if prof.fc_of(p) == 4:
                self._put(p, None)
            else:
                for i in range(p.size):
                    self.regs[3].setdefault(prof.protocol_address(p.address) + i, 0)
        for cap in prof.capabilities.values():
            for v in cap.variants:
                for addr in [s.address for s in v.steps] + [r.address for r in v.readback]:
                    self.regs[3].setdefault(prof.protocol_address(addr), 0)
        for addr, val in prof.sim.holding_defaults.items():
            self.regs[3][prof.protocol_address(addr)] = val
        for ident in prof.identity:
            self.regs[prof.fc_of(ident)][prof.protocol_address(ident.address)] = ident.equals
        statics: dict[str, Value] = {
            "slave_address": self.slave_id,
            "serial_number": f"SIM{self.slave_id:03d}{stable_seed(self.name) % 100000:05d}",
            "part_number": "SIM",
        }
        for p in prof.points:
            if p.name in statics:
                self._put(p, statics[p.name])
            elif p.enum is not None and p.name in ("model_code", "grid_standard"):
                self._put(p, next(iter(prof.enums[p.enum])))
            elif p.type is PointType.ASCII:
                self._put(p, "")

    # ---- physics ---------------------------------------------------------
    def ac_power_w(self, t: datetime) -> float:
        if self.condition != "running":
            return 0.0
        return min(self._dc_power_w(t) * 0.975, self.nominal_w * self.limit_pct / 100.0)

    def _dc_power_w(self, t: datetime) -> float:
        g = poa_irradiance(t, self.loc, self.clouds)
        t_cell = ambient_temp_c(t, self.loc) + g / 800 * 25
        p = self.nominal_w * self.dc_ratio * self.perf * g / 1000 * (1 - 0.004 * (t_cell - 25))
        return max(0.0, p)

    def _integrate(self, now: datetime) -> None:
        t = self.last
        while t < now:
            step = min(MAX_STEP_S, (now - t).total_seconds())
            mid = t + timedelta(seconds=step / 2)
            e = self.ac_power_w(mid) * step / 3600
            nxt = t + timedelta(seconds=step)
            lt, ln = t.astimezone(self.tz), nxt.astimezone(self.tz)
            if ln.date() != lt.date():
                self.energy_day_wh = 0.0
                if ln.isocalendar().week != lt.isocalendar().week:
                    self.energy_week_wh = 0.0
                if ln.month != lt.month:
                    self.energy_month_wh = 0.0
                if ln.year != lt.year:
                    self.energy_year_wh = 0.0
            for attr in (
                "energy_total_wh",
                "energy_partial_wh",
                "energy_day_wh",
                "energy_week_wh",
                "energy_month_wh",
                "energy_year_wh",
            ):
                setattr(self, attr, getattr(self, attr) + e)
            t = nxt
        self.last = now

    def update(self, now: datetime) -> None:
        if now < self.last:
            return
        self._integrate(now)
        ac = self.ac_power_w(now)
        amb = ambient_temp_c(now, self.loc)
        dc_total = ac / 0.975 if ac > 0 else 0.0
        v_ac = 230.0 + 2.0 * (ac / self.nominal_w)
        cond: Condition = self.condition if self.condition != "running" or ac > 0 else "idle"
        truth: dict[str, Value] = {
            "ac_power_w": ac,
            "ac_voltage_v": v_ac,
            "ac_current_a": ac / (3 * v_ac),
            "frequency_hz": 50.0 + 0.02 * ((now.second % 10) - 5) / 5,
            "cos_phi": 1.0 if ac > 0 else 0.0,
            "energy_day_wh": self.energy_day_wh,
            "energy_total_wh": self.energy_total_wh,
            "energy_partial_wh": self.energy_partial_wh,
            "energy_week_wh": self.energy_week_wh,
            "energy_month_wh": self.energy_month_wh,
            "energy_year_wh": self.energy_year_wh,
            "temp_inverter_c": amb + 25 * ac / self.nominal_w,
            "temp_booster_c": amb + 30 * ac / self.nominal_w,
            "iso_resistance_mohm": self.iso,
            "heartbeat": int((now - self.start).total_seconds()) & 0xFFFF,
        }
        for ch, share in ((1, self.dc_split), (2, 1 - self.dc_split)):
            p = dc_total * share
            v = self.vmp if p > 0 else 0.0
            truth[f"dc{ch}_power_w"] = p
            truth[f"dc{ch}_voltage_v"] = v
            truth[f"dc{ch}_current_a"] = p / v if v else 0.0
        truth.update(self.profile.sim.states.get(cond, {}))
        names = {p.name: p for p in self.profile.points}
        self.truth = {k: v for k, v in truth.items() if k in names}
        for k, v in self.truth.items():
            self._put(names[k], v)

    # ---- Modbus access ---------------------------------------------------
    def read(self, fc: int, address: int, count: int, now: datetime) -> list[int] | int:
        """Return registers or a Modbus exception code."""
        regs = self.regs.get(fc)
        if regs is None or any(a not in regs for a in range(address, address + count)):
            return ILLEGAL_ADDRESS
        self.update(now)
        return [regs[a] for a in range(address, address + count)]

    def write(self, address: int, values: list[int], now: datetime) -> int | None:
        """Store holding registers; returns an exception code or None. Control behavior: step 05b."""
        regs = self.regs[3]
        if any(a not in regs for a in range(address, address + len(values))):
            return ILLEGAL_ADDRESS
        self.update(now)
        for i, v in enumerate(values):
            regs[address + i] = v
        return None
