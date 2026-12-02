"""Import the legacy script's inverters.json into a Fleet (data/fleet.yaml).

The legacy format is not formally documented, so the importer is tolerant:

* single gateway: ``{"gateway": {"ip"|"host", "port"}, "inverters": [...]}``, or
  ``{"ip"|"host", "port", "inverters": [...]}``, or a bare list of inverters (host via ``--host``)
* multi gateway: ``{"sites"|"gateways": [{"site"|"name"|"code", "ip"|"host", "port", "inverters": [...]}]}``
  or a mapping ``{"GES01": {...single...}, "GES02": {...}}``

Inverter fields (aliases): name; slave_id|slave|unit|unit_id|id|address; tags|tag; power_high|power_med|
power_low (percent); nominal_kw|kw|power_kw.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from sunowl.core.models import Device, Fleet, Gateway, Org, Presets, Site

PROFILE = "abb_trio_gt05"
DEFAULT_NOMINAL_KW = 27.6
PRESET_DEFAULTS = {"high": 100.0, "med": 50.0, "low": 30.0}
SLAVE_KEYS = ("slave_id", "slave", "unit", "unit_id", "id", "address")
HOST_KEYS = ("host", "ip", "gateway_ip", "address")
SITE_KEYS = ("site", "code", "name", "site_code")


class LegacyImportError(ValueError):
    pass


@dataclass
class ImportResult:
    fleet: Fleet | None
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


def _first(d: dict[str, Any], keys: tuple[str, ...]) -> Any:
    for k in keys:
        if k in d and d[k] not in (None, ""):
            return d[k]
    return None


def _gateway_groups(data: Any, default_site: str, default_host: str | None) -> list[dict[str, Any]]:
    """Normalize all supported layouts to [{site, host, port, inverters}]."""
    if isinstance(data, list):
        return [{"site": default_site, "host": default_host, "port": None, "inverters": data}]
    if not isinstance(data, dict):
        raise LegacyImportError("JSON kökü liste ya da nesne olmalı")
    for key in ("sites", "gateways"):
        if isinstance(data.get(key), list):
            groups: list[dict[str, Any]] = []
            for i, g in enumerate(data[key], start=1):
                groups.extend(_gateway_groups(g, _first(g, SITE_KEYS) or f"{default_site}-{i}", default_host))
            return groups
    if "inverters" in data:
        gw_raw = data.get("gateway")
        gw: dict[str, Any] = gw_raw if isinstance(gw_raw, dict) else data
        return [
            {
                "site": _first(data, SITE_KEYS) if _first(data, SITE_KEYS) is not None else default_site,
                "host": _first(gw, HOST_KEYS) or default_host,
                "port": gw.get("port"),
                "inverters": data["inverters"],
            }
        ]
    if data and all(isinstance(v, (dict, list)) for v in data.values()):  # {"GES01": {...}, ...}
        out: list[dict[str, Any]] = []
        for site, sub in data.items():
            out.extend(_gateway_groups(sub, str(site), default_host))
        return out
    raise LegacyImportError("tanınmayan format: 'inverters', 'sites' veya 'gateways' bulunamadı")


def import_legacy(
    data: Any,
    *,
    site: str = "GES01",
    org_id: str = "default",
    org_name: str = "Default",
    host: str | None = None,
    nominal_kw: float = DEFAULT_NOMINAL_KW,
) -> ImportResult:
    res = ImportResult(fleet=None)
    try:
        groups = _gateway_groups(data, site, host)
    except LegacyImportError as e:
        res.errors.append(str(e))
        return res

    sites: dict[str, list[Gateway]] = {}
    for g in groups:
        code = str(g["site"])
        gw_code = f"{code}-GW{len(sites.get(code, [])) + 1}"
        if not g["host"]:
            res.errors.append(f"{gw_code}: gateway adresi yok (--host ile verin)")
            continue
        devices: list[Device] = []
        seen: dict[int, str] = {}
        for i, inv in enumerate(g["inverters"], start=1):
            if not isinstance(inv, dict):
                res.errors.append(f"{gw_code} #{i}: inverter nesne değil")
                continue
            slave = _first(inv, SLAVE_KEYS)
            name = str(inv.get("name") or f"{code}-INV{slave}")
            if slave is None:
                res.errors.append(f"{gw_code} {name}: slave_id yok")
                continue
            slave = int(slave)
            if slave in seen:
                res.errors.append(f"{gw_code}: slave_id {slave} tekrar ediyor ({seen[slave]}, {name})")
                continue
            seen[slave] = name
            presets: dict[str, float] = {}
            for level, default in PRESET_DEFAULTS.items():
                v = inv.get(f"power_{level}")
                if v is None:
                    presets[level] = default
                    res.warnings.append(f"{name}: power_{level} yok, {default:g} kullanıldı")
                else:
                    presets[level] = float(v)
            tags_raw = inv.get("tags", inv.get("tag", []))
            tags = tuple(str(t) for t in (tags_raw if isinstance(tags_raw, list) else [tags_raw]) if t)
            kw = _first(inv, ("nominal_kw", "kw", "power_kw"))
            if kw is None:
                kw = nominal_kw
                res.warnings.append(f"{name}: nominal_kw yok, {nominal_kw:g} kullanıldı")
            try:
                devices.append(
                    Device(
                        name=name,
                        slave_id=slave,
                        profile=PROFILE,
                        tags=tags,
                        presets=Presets(**presets),
                        enabled=bool(inv.get("enabled", True)),
                        nominal_kw=float(kw),
                    )
                )
            except ValidationError as e:
                msgs = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
                res.errors.append(f"{gw_code} {name}: {msgs}")
        port = int(g["port"]) if g["port"] else 502
        sites.setdefault(code, []).append(Gateway(code=gw_code, host=str(g["host"]), port=port, devices=tuple(devices)))

    if res.errors:
        return res
    site_models = [
        Site(
            code=code,
            name=code,
            installed_kw=round(sum(d.nominal_kw for gw in gws for d in gw.devices), 1) or 1.0,
            gateways=tuple(gws),
        )
        for code, gws in sites.items()
    ]
    res.fleet = Fleet(org=Org(id=org_id, name=org_name), sites=tuple(site_models))
    return res
