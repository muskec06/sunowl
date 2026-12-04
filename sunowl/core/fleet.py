"""Fleet YAML loading and validation."""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from sunowl.core.models import Device, Fleet, Gateway, Org, Site
from sunowl.drivers.profile import PROFILES_DIR, load_profiles


class FleetConfigError(ValueError):
    """Fleet config is invalid; message is human readable (one problem per line)."""


def available_profiles(directory: Path = PROFILES_DIR) -> set[str]:
    return {p.stem for p in directory.glob("*.yaml")}


def _format_validation(err: ValidationError) -> str:
    lines: list[str] = []
    for e in err.errors():
        loc = ".".join(str(x) for x in e["loc"])
        msg = e["msg"].removeprefix("Value error, ")
        lines.append(f"{loc}: {msg}" if loc else msg)
    return "\n".join(lines)


def parse_fleet(data: Any, known_profiles: Iterable[str] | None = None) -> Fleet:
    try:
        fleet = Fleet.model_validate(data)
    except ValidationError as e:
        raise FleetConfigError(_format_validation(e)) from None
    known = set(available_profiles() if known_profiles is None else known_profiles)
    unknown = sorted(fleet.profiles_used() - known)
    if unknown:
        raise FleetConfigError(f"bilinmeyen profil: {', '.join(unknown)} (mevcut: {', '.join(sorted(known)) or '-'})")
    if known_profiles is None:
        kinds = {name: p.meta.kind for name, p in load_profiles().items()}
        wrong = [
            f"{d.name}: kind {d.kind}, profil {d.profile} → {kinds[d.profile]}"
            for s in fleet.sites
            for g in s.gateways
            for d in g.devices
            if kinds.get(d.profile, d.kind) != d.kind
        ]
        if wrong:
            raise FleetConfigError("cihaz türü profille uyuşmuyor: " + "; ".join(wrong))
    return fleet


def load_fleet(path: str | Path, known_profiles: Iterable[str] | None = None) -> Fleet:
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FleetConfigError(f"config bulunamadı: {p}") from None
    except yaml.YAMLError as e:
        raise FleetConfigError(f"YAML hatası ({p}): {e}") from None
    return parse_fleet(data, known_profiles)


# Slave layout of the first customer: 5 strings x 7 inverters -> 11-17, 21-27, ..., 51-57.
def sim_slave_layout(inverters: int = 35, per_string: int = 7) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for i in range(inverters):
        string_no, pos = divmod(i, per_string)
        out.append(((string_no + 1) * 10 + pos + 1, f"string{string_no + 1}"))
    return out


def sim_fleet(
    sites: int = 10,
    inverters: int = 35,
    base_port: int = 15020,
    profile: str = "abb_trio_gt05",
    nominal_kw: float = 27.6,
    meter: str | None = None,
    sensor: str | None = None,
) -> Fleet:
    """Simulator fleet: GES01..GESnn on 127.0.0.1:base_port+n (no real IPs)."""
    site_list: list[Site] = []
    for n in range(1, sites + 1):
        code = f"GES{n:02d}"
        devices = tuple(
            Device(name=f"{code}-INV{slave}", slave_id=slave, profile=profile, tags=(tag,), nominal_kw=nominal_kw)
            for slave, tag in sim_slave_layout(inverters)
        )
        if meter:  # grid-connection meter and irradiance sensor on the same RS-485 line (slaves 200/201)
            devices += (Device(name=f"{code}-METER", slave_id=200, profile=meter, kind="meter"),)
        if sensor:
            devices += (Device(name=f"{code}-IRR", slave_id=201, profile=sensor, kind="weather"),)
        gw = Gateway(code=f"{code}-GW1", host="127.0.0.1", port=base_port + n, devices=devices)
        site_list.append(
            Site(
                code=code,
                name=f"GES {n:02d} (sim)",
                installed_kw=round(nominal_kw * inverters, 1),
                lat=round(38.4 + 0.05 * (n - 1), 4),  # same spot the simulator puts the site
                lon=round(27.1 + 0.1 * (n - 1), 4),
                writes=True,  # simulator only: control is allowed
                gateways=(gw,),
            )
        )
    return Fleet(org=Org(id="demo", name="Demo Org"), sites=tuple(site_list))


class _FlowDict(dict[str, Any]):
    pass


class _Dumper(yaml.SafeDumper):
    pass


_Dumper.add_representer(
    _FlowDict, lambda d, v: d.represent_mapping("tag:yaml.org,2002:map", v.items(), flow_style=True)
)


def dump_fleet(fleet: Fleet) -> str:
    """Compact YAML: defaults omitted, one device per line."""
    data = fleet.model_dump(mode="json", exclude_defaults=True)
    for site in data.get("sites", []):
        for gw in site.get("gateways", []):
            gw["devices"] = [_FlowDict(d) for d in gw.get("devices", [])]
    return yaml.dump(data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=200)
