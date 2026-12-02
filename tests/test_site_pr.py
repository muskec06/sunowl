"""Site output from the grid meter, POA irradiation and PR from a simulated day (Faz 8/05b)."""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy import select

from sunowl.analytics.rollup import rollup_day
from sunowl.analytics.site import performance_ratio
from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import DeviceRow, DeviceStatusRow, MeasurementRow, SiteDailyRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.reports.data import build_site_report
from sunowl.reports.render import to_html
from sunowl.sim.clock import ManualClock
from sunowl.sim.fleet import SimFleet
from sunowl.sim.physics import poa_irradiance

TZ = ZoneInfo("Europe/Istanbul")
DAY = date(2026, 6, 21)
PW = "correct-horse-1"


def test_performance_ratio() -> None:
    assert performance_ratio(800_000, 100, 10_000) == pytest.approx(0.8)
    assert performance_ratio(800_000, 100, 50) is None and performance_ratio(1, 100, None) is None


async def test_site_day_from_meter_and_sensor(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    fleet = sim_fleet(1, 4, meter="janitza_umg", sensor="irradiance_sensor")
    start = datetime.combine(DAY - timedelta(days=1), time(21), TZ).astimezone(UTC)
    sim = SimFleet(fleet, ManualClock(start), seed=5)
    devs = {d.name: d for gw in sim.gateways.values() for d in gw.devices.values()}
    dc_kwp = sum(d.nominal_w * d.dc_ratio for n, d in devs.items() if "INV" in n) / 1000
    site = fleet.sites[0].model_copy(update={"dc_kwp": round(dc_kwp, 2)})
    eng = make_engine(db_url)
    sf = session_factory(eng)
    async with sf() as s, s.begin():
        await sync_fleet(s, fleet.model_copy(update={"sites": (site,)}))
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        ids = dict((await s.execute(select(DeviceRow.name, DeviceRow.id))).all())
    meter, irr = devs["GES01-METER"], devs["GES01-IRR"]
    t, step = start, timedelta(minutes=5)
    h_truth = inv_truth = exp_truth = 0.0
    exp0 = None
    rows: list[MeasurementRow] = []
    while t < datetime.combine(DAY + timedelta(days=1), time(3), TZ).astimezone(UTC):
        t += step
        for d in devs.values():
            d.update(t)
        lt = t.astimezone(TZ)
        if lt.date() == DAY:
            h_truth += poa_irradiance(t, irr.loc, irr.clouds) * step.total_seconds() / 3600
            if exp0 is None:
                exp0 = meter.energy_total_wh
        if lt.date() == DAY and lt.time() >= time(23, 55):
            inv_truth = sum(d.energy_day_wh for n, d in devs.items() if "INV" in n)
            exp_truth = meter.energy_total_wh - (exp0 or 0.0)
        for name, d in devs.items():
            v = d.truth
            extra = {k: v[k] for k in ("energy_export_wh", "energy_import_wh", "irradiance_w_m2") if k in v}
            rows.append(
                MeasurementRow(
                    ts=t,
                    device_id=ids[name],
                    org_id="demo",
                    ac_power_w=None if "IRR" in name else float(v["ac_power_w"]),  # type: ignore[arg-type]
                    energy_total_wh=float(v["energy_total_wh"]) if "INV" in name else None,  # type: ignore[arg-type]
                    extra=extra or None,
                )
            )
    async with sf() as s, s.begin():
        s.add_all(rows)
        for name in ("GES01-METER", "GES01-IRR"):
            s.add(DeviceStatusRow(device_id=ids[name], org_id="demo", status="online", last_seen=t,
                                  last_values={"ac_power_w": 41_000.0, "irradiance_w_m2": 812.5}))  # fmt: skip
    async with sf() as s, s.begin():
        await rollup_day(s, "demo", DAY)
    async with sf() as s:
        r = await s.scalar(select(SiteDailyRow))
        assert r is not None
        site_id = await s.scalar(select(SiteRow.id))
        rep = await build_site_report(s, "demo", site_id or 0, DAY, DAY)
    assert r.inverter_wh == pytest.approx(inv_truth, rel=0.005)
    assert r.export_wh == pytest.approx(exp_truth, rel=0.005)
    assert r.export_wh == pytest.approx(r.inverter_wh * 0.985, rel=0.01)
    assert r.irradiation_wh_m2 == pytest.approx(h_truth, rel=0.01) and h_truth > 3000
    assert r.pr is not None and 0.75 < r.pr < 0.98
    assert rep.pr == pytest.approx(r.pr) and rep.export_wh == pytest.approx(r.export_wh)
    assert "Performans oranı" in to_html(rep)
    await eng.dispose()
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        assert (await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})).status_code == 200
        days = (await c.get("/analytics/sites", params={"start": DAY.isoformat(), "end": DAY.isoformat()})).json()
        summ = (await c.get(f"/sites/{site_id}/summary")).json()
        await c.aclose()
    assert days[0]["site"] == "GES01" and days[0]["loss_pct"] == pytest.approx(1.5, abs=0.5)
    assert days[0]["pr"] == pytest.approx(r.pr, abs=1e-4)
    assert summ["export_w"] == 41_000 and summ["irradiance_w_m2"] == 812.5
