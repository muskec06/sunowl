"""Simulated device: register maps generated from a profile + PV physics."""

from __future__ import annotations

import math
import random
import zlib
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sunowl.drivers.codec import Value, decode_step, encode_point, encode_step
from sunowl.drivers.profile import Condition, Point, PointType, Profile
from sunowl.sim.physics import CloudModel, Location, ambient_temp_c, poa_irradiance

ILLEGAL_ADDRESS = 0x02
MAX_STEP_S = 60.0
FUSE_BOARD_SHARE = 0.5  # share of simulated inverters with a Fuse Control Board
STRINGS_PER_MPPT = 4  # used inputs per MPPT (A-D); the remaining board inputs read 0 A


def stable_seed(*parts: object) -> int:
    return zlib.crc32("|".join(str(p) for p in parts).encode())


def _i16(v: int) -> int:
    return v - 0x10000 if v & 0x8000 else v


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
        self.limit_pct = 100.0  # actual (ramped) active power limit
        self.condition: Condition = "running"
        # control command state: (mode, percent, time of last write)
        self.cmd_mode: str = "none"
        self.cmd_pct = 100.0
        self.cmd_t: datetime = start
        # fault injection
        self.unresponsive = False
        self.busy = False
        self.alarm_code: int | None = None
        self.underperform = 1.0
        self.energy_total_wh = rng.uniform(50e6, 150e6)
        self.energy_partial_wh = rng.uniform(0, 5e6)
        self.energy_day_wh = 0.0
        self.energy_week_wh = rng.uniform(0, 1e6)
        self.energy_month_wh = rng.uniform(0, 3e6)
        self.energy_year_wh = rng.uniform(0, 30e6)
        # string monitoring (Faz 7/03): board presence, per-string spread, injected string factor and status words
        self.fuse_board = rng.random() < FUSE_BOARD_SHARE
        self.string_weight = {s: rng.uniform(0.98, 1.02) for s in profile.strings.currents}
        self.string_factor: dict[str, float] = {}  # 0 = open string / blown fuse, 0.6 = degraded or soiled
        self.fuse_status = [0] * len(profile.strings.status_points)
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
        sf = 0
        if p.scale_sf is not None:
            sp = self.profile.point(p.scale_sf)
            sf = _i16(self.regs[self.profile.fc_of(sp)].get(self.profile.protocol_address(sp.address), 0))
        for i, r in enumerate(encode_point(p, value, self.profile.word_order_of(p), sf)):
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
        self._set_f32(prof.sim.control.permanent_pf, 1.0)
        statics: dict[str, Value] = {
            "slave_address": self.slave_id,
            "serial_number": f"SIM{self.slave_id:03d}{stable_seed(self.name) % 100000:05d}",
            "part_number": "SIM",
            "x_manufacturer": prof.meta.vendor,
            "x_model": prof.meta.models[0] if prof.meta.models else "",
            "x_model_name": prof.meta.models[0] if prof.meta.models else "",
        }
        for p in prof.points:
            if p.name in statics:
                self._put(p, statics[p.name])
            elif p.enum is not None and p.name in ("model_code", "grid_standard"):
                self._put(p, next(iter(prof.enums[p.enum])))
            elif p.type is PointType.ASCII:
                self._put(p, "")
        for ident in prof.identity:  # last: identity registers may overlap static text points
            self.regs[prof.fc_of(ident)][prof.protocol_address(ident.address)] = ident.equals

    # ---- physics ---------------------------------------------------------
    def ac_power_w(self, t: datetime) -> float:
        if self.condition != "running":
            return 0.0
        return min(self._dc_power_w(t) * 0.975 * self.underperform, self.nominal_w * self.limit_pct / 100.0)

    def used_strings(self) -> list[str]:
        st = self.profile.strings
        return [s for s in st.currents if "ABCDEFGH".index(s[len(st.mppt(s)) :][:1] or "A") < STRINGS_PER_MPPT]

    def string_share(self) -> float:
        """Share of the array still delivering (open strings lose their power, board or not)."""
        used = self.used_strings()
        return sum(self.string_factor.get(s, 1.0) for s in used) / len(used) if used else 1.0

    def _dc_power_w(self, t: datetime) -> float:
        g = poa_irradiance(t, self.loc, self.clouds)
        t_cell = ambient_temp_c(t, self.loc) + g / 800 * 25
        p = self.nominal_w * self.dc_ratio * self.perf * g / 1000 * (1 - 0.004 * (t_cell - 25))
        return max(0.0, p * self.string_share())

    def _integrate(self, now: datetime) -> None:
        t = self.last
        while t < now:
            ramping = self.limit_pct != self.target_pct(t)
            step = min(1.0 if ramping else MAX_STEP_S, (now - t).total_seconds())
            self._ramp(t, step)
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
        self._ramp(now, 0.0)  # instant when no ramp configured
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
            "cos_phi": self.cos_phi(ac),
            "ac_reactive_power_var": self.reactive_var(ac),
            "energy_day_wh": self.energy_day_wh,
            "energy_total_wh": self.energy_total_wh,
            "energy_partial_wh": self.energy_partial_wh,
            "energy_week_wh": self.energy_week_wh,
            "energy_month_wh": self.energy_month_wh,
            "energy_year_wh": self.energy_year_wh,
            "temp_inverter_c": amb + 25 * ac / self.nominal_w,
            "temp_booster_c": amb + 30 * ac / self.nominal_w,
            "iso_resistance_mohm": self.iso,
            "dc_power_w": dc_total,
            "heartbeat": int((now - self.start).total_seconds()) & 0xFFFF,
        }
        st = self.profile.strings
        mppts = [int(m) for m in st.mppts()] or [1, 2]
        n = len(mppts)
        shares = [self.dc_split, 1 - self.dc_split] if n == 2 else [1 / n] * n
        for ch, share in zip(mppts, shares, strict=True):
            p = dc_total * share
            v = self.vmp if p > 0 else 0.0
            truth[f"dc{ch}_power_w"] = p
            truth[f"dc{ch}_voltage_v"] = v
            truth[f"dc{ch}_current_a"] = p / v if v else 0.0
        truth["x_fuse_board_present"] = int(self.fuse_board)
        if self.fuse_board or self.profile.sim.strings_always:
            used = set(self.used_strings())
            for ch in mppts:
                names = [s for s in st.currents if st.mppt(s) == str(ch)]
                w = {s: self.string_weight[s] * self.string_factor.get(s, 1.0) if s in used else 0.0 for s in names}
                total = sum(w.values())
                i_ch = float(truth[f"dc{ch}_current_a"] or 0.0)  # type: ignore[arg-type]
                for s in names:
                    point = st.currents[s]
                    truth[point] = i_ch * w[s] / total if total else 0.0
                    if point.endswith("_current_a"):  # string voltage = its MPPT voltage
                        truth[point.removesuffix("_current_a") + "_voltage_v"] = truth[f"dc{ch}_voltage_v"]
            for name, v in zip(self.profile.strings.status_points, self.fuse_status, strict=True):
                truth[name] = v
        self.extra_truth(now, truth)
        truth.update(self.profile.sim.states.get(cond, {}))
        if self.alarm_code is not None:
            truth["alarm"] = self.alarm_code
        names = {p.name: p for p in self.profile.points}
        for k, v in truth.items():
            if k in names:
                self._put(names[k], v)
        truth["active_power_limit_pct"] = self.limit_pct
        self.truth = {k: v for k, v in truth.items() if k in names or k == "active_power_limit_pct"}

    def extra_truth(self, now: datetime, truth: dict[str, Value]) -> None:
        """Hook for other device kinds (meter, sensor) to add their own values."""

    # ---- Modbus access ---------------------------------------------------
    def read(self, fc: int, address: int, count: int, now: datetime) -> list[int] | int:
        """Return registers or a Modbus exception code."""
        regs = self.regs.get(fc)
        if regs is None or any(a not in regs for a in range(address, address + count)):
            return ILLEGAL_ADDRESS
        self.update(now)
        return [regs[a] for a in range(address, address + count)]

    def write(self, address: int, values: list[int], now: datetime) -> int | None:
        """Write holding registers and apply control semantics (profile ``sim.control``)."""
        regs = self.regs[3]
        if any(a not in regs for a in range(address, address + len(values))):
            return ILLEGAL_ADDRESS
        self.update(now)
        for i, v in enumerate(values):
            regs[address + i] = v
            self._on_write(self.profile.transport.address_base + address + i, v, now)
        self.update(now)
        return None

    # ---- reactive (ek/04b) -------------------------------------------------
    def _set_f32(self, plc: int | None, value: float) -> None:
        if plc is None:
            return
        a = self.profile.protocol_address(plc)
        self.regs[3][a], self.regs[3][a + 1] = encode_step(value, "f32", self.profile.transport.default_word_order)

    def _f32(self, plc: int) -> float:
        a = self.profile.protocol_address(plc)
        regs = [self.regs[3].get(a, 0), self.regs[3].get(a + 1, 0)]
        return decode_step(regs, "f32", self.profile.transport.default_word_order)

    def reactive_var(self, ac: float) -> float:
        """Inverter Q from its reactive setting, SunOwl convention (capacitive > 0); the profile signs the wire."""
        c = self.profile.sim.control
        if c.reactive_mode is None or ac <= 0:
            return 0.0
        if self._reg(c.reactive_mode, 0) == 1 and c.permanent_q_pct is not None:
            return -_i16(self._reg(c.permanent_q_pct)) / 100 * self.nominal_w  # negative setpoint = capacitive
        if c.permanent_pf is None:
            return 0.0
        pf = self._f32(c.permanent_pf)
        if not math.isfinite(pf) or not 0.8 <= abs(pf) < 1:
            return 0.0
        q = ac * math.tan(math.acos(abs(pf)))
        return q if pf < 0 else -q

    def cos_phi(self, ac: float) -> float:
        if ac <= 0:
            return 0.0
        return ac / math.hypot(ac, self.reactive_var(ac))

    # ---- control semantics -------------------------------------------------
    def _reg(self, plc: int | None, default: int = 0) -> int:
        if plc is None:
            return default
        return self.regs[3].get(self.profile.protocol_address(plc), default)

    def _set_reg(self, plc: int | None, value: int) -> None:
        if plc is not None:
            self.regs[3][self.profile.protocol_address(plc)] = value

    def _pct(self, raw: int) -> float:
        c = self.profile.sim.control
        pct = raw / 10 if c.unit is not None and self._reg(c.unit, 1) == 0 else float(raw)
        return max(0.0, min(100.0, pct))

    def _on_write(self, plc: int, v: int, now: datetime) -> None:
        c = self.profile.sim.control
        if c.limit_pct is not None and plc in (c.limit_pct, c.limit_enable, c.revert_s):
            if self._reg(c.limit_enable, c.limit_enable_value) == c.limit_enable_value:
                pct = _i16(self._reg(c.limit_pct)) * c.limit_scale * 10.0 ** _i16(self._reg(c.limit_sf, 0))
                self.cmd_mode = "dynamic" if self._reg(c.revert_s, 0) > 0 else "permanent"
                self.cmd_pct, self.cmd_t = max(0.0, min(100.0, pct)), now
            else:
                self.cmd_mode, self.cmd_pct = "none", 100.0
        elif c.connect is not None and plc == c.connect:
            if v == c.connect_off:
                self.condition = "remote_off"
            elif v == c.connect_on and self.condition == "remote_off":
                self.condition = "fault" if self.alarm_code is not None else "running"
        elif plc == c.mode:
            if v == 1:
                self.cmd_mode, self.cmd_pct = "permanent", self._pct(self._reg(c.permanent_power, 100))
            else:
                self.cmd_mode, self.cmd_pct, self.cmd_t = "dynamic", self._pct(self._reg(c.dynamic_power, 100)), now
        elif plc == c.dynamic_power and self._reg(c.mode, 0) == 0:
            self.cmd_mode, self.cmd_pct, self.cmd_t = "dynamic", self._pct(v), now
        elif plc == c.permanent_power and self._reg(c.mode, 0) == 1:
            self.cmd_mode, self.cmd_pct = "permanent", self._pct(v)
        elif plc == c.legacy_dynamic_power:
            self.cmd_mode, self.cmd_pct, self.cmd_t = "dynamic", max(0.0, min(100.0, float(v))), now
        elif plc == c.legacy_permanent_power:
            self.cmd_mode, self.cmd_pct = "permanent", max(0.0, min(100.0, float(v)))
        elif plc in (c.reset_power, c.legacy_reset_power) and v == 1:
            self.cmd_mode, self.cmd_pct = "permanent", 100.0
            full = 1000 if c.unit is not None and self._reg(c.unit, 1) == 0 else 100
            self._set_reg(c.permanent_power, full)
            self._set_reg(c.legacy_permanent_power, 100)
            self._set_reg(plc, 0)
        elif plc == c.reset_reactive and v == 1:  # PF -> 1, Q -> 0; the toggle returns to 0
            self._set_reg(c.permanent_q_pct, 0)
            self._set_f32(c.permanent_pf, 1.0)
            self._set_reg(plc, 0)
        elif plc == c.remote_off:
            if v == 1:
                self.condition = "remote_off"
            elif self.condition == "remote_off":
                self.condition = "fault" if self.alarm_code is not None else "running"
        elif plc == c.alarm_reset and v == 1:
            self.alarm_code = None
            if self.condition == "fault":
                self.condition = "running"
            self._set_reg(plc, 0)

    def target_pct(self, t: datetime) -> float:
        c = self.profile.sim.control
        if self.cmd_mode == "dynamic":
            timeout_s = self._reg(c.revert_s, 0) if c.revert_s is not None else self._reg(c.dynamic_timeout_min, 0) * 60
            if timeout_s > 0 and (t - self.cmd_t).total_seconds() > timeout_s:
                return 100.0  # keepalive missed: inverter falls back to full power (D-007)
            return self.cmd_pct
        if self.cmd_mode == "permanent":
            return self.cmd_pct
        return 100.0

    def _ramp(self, t: datetime, dt: float) -> None:
        c = self.profile.sim.control
        target = self.target_pct(t)
        ramp_s = self._reg(c.ramp, 0) * c.ramp_step_s
        if ramp_s <= 0:
            self.limit_pct = target
            return
        delta = 100.0 / ramp_s * dt
        diff = target - self.limit_pct
        self.limit_pct = target if abs(diff) <= delta else self.limit_pct + (delta if diff > 0 else -delta)

    # ---- fault injection ---------------------------------------------------
    def set_alarm(self, code: int) -> None:
        self.alarm_code = code
        if self.condition != "remote_off":
            self.condition = "fault"

    def clear_faults(self) -> None:
        self.unresponsive = self.busy = False
        self.underperform = 1.0
        self.string_factor.clear()
        self.fuse_status = [0] * len(self.fuse_status)
        if self.alarm_code is not None:
            self.alarm_code = None
            if self.condition == "fault":
                self.condition = "running"


METER_LOSS = 0.015  # cabling + transformer losses between the inverters and the grid meter
AUX_LOAD = 0.002  # night auxiliary consumption, fraction of the site's nominal power
CAP_NIGHT = 0.0002  # night capacitive Q (var per W nominal): ~0.2 kvar at 1 MW, ~10 % of the night import
TRAFO_Q = 0.02  # daytime inductive reactive power absorbed by the transformer, fraction of the export


class SimMeter(SimInverter):
    """Grid-connection meter: export = sum of the site's simulated inverters minus losses (Faz 8/05)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.siblings: list[SimInverter] = []
        self.energy_import_wh = random.Random(stable_seed("import", kwargs.get("name", ""))).uniform(1e5, 1e6)
        super().__init__(*args, **kwargs)
        self.energy_total_wh = 0.0

    def ac_power_w(self, t: datetime) -> float:
        return sum(s.ac_power_w(t) for s in self.siblings) * (1 - METER_LOSS)

    def extra_truth(self, now: datetime, truth: dict[str, Value]) -> None:
        ac = float(truth["ac_power_w"] or 0.0)  # type: ignore[arg-type]
        nominal = sum(s.nominal_w for s in self.siblings) or 1.0
        # Night: auxiliary consumption is drawn from the grid (import counter grows) and the idle inverters' filters /
        # AC cabling are capacitive. Day: the step-up transformer absorbs inductive reactive power (ek/04a1).
        # Sign convention as the profiles: export-positive, so capacitive (delivered) Q > 0, inductive Q < 0.
        importing = ac <= 0
        p_import = AUX_LOAD * nominal if importing else 0.0
        last = getattr(self, "_import_last", None)
        if last is not None and now > last:
            self.energy_import_wh += p_import * (now - last).total_seconds() / 3600
        self._import_last = now
        if importing:
            truth["ac_power_w"] = -p_import
        inv_q = 0.0 if importing else sum(s.reactive_var(s.ac_power_w(now)) for s in self.siblings)  # ek/04b
        truth["ac_reactive_power_var"] = CAP_NIGHT * nominal if importing else -TRAFO_Q * ac + inv_q
        truth["cos_phi"] = 1.0 if not importing else 0.0
        truth["ac_voltage_v"] = 231.0 + 2.0 * ac / nominal
        truth["ac_current_a"] = abs(float(truth["ac_power_w"])) / (3 * float(truth["ac_voltage_v"]))  # type: ignore[arg-type]
        truth["energy_export_wh"] = self.energy_total_wh
        truth["energy_import_wh"] = self.energy_import_wh


class SimSensor(SimInverter):
    """Irradiance / temperature sensor at the site's plane of array."""

    def ac_power_w(self, t: datetime) -> float:
        return 0.0

    def extra_truth(self, now: datetime, truth: dict[str, Value]) -> None:
        g = poa_irradiance(now, self.loc, self.clouds)
        amb = ambient_temp_c(now, self.loc)
        truth.update(
            {"irradiance_w_m2": g, "temp_module_c": amb + g / 800 * 25, "temp_ambient_c": amb, "wind_speed_m_s": 2.0}
        )
