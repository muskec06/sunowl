"""Site reports: data from the rollup and alarms, HTML/PDF/Excel rendering, download API."""

import asyncio
import io
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest
from openpyxl import load_workbook
from sqlalchemy import select

from sunowl.api.admin import add_user
from sunowl.api.app import create_app
from sunowl.api.settings import Settings
from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import upgrade
from sunowl.db.schema import DeviceRow, EnergyDailyRow, EventRow, SiteRow
from sunowl.db.sync import sync_fleet
from sunowl.reports.data import build_site_report
from sunowl.reports.render import num, title, to_html, to_pdf, to_xlsx

TZ = ZoneInfo("Europe/Istanbul")
PW = "correct-horse-1"
APR = date(2026, 4, 1)


def L(d: date, h: int, m: int = 0) -> datetime:
    return datetime.combine(d, time(h, m), TZ).astimezone(UTC)


async def _seed(db_url: str) -> dict[str, int]:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s, s.begin():
        await sync_fleet(s, sim_fleet(2, 3))
        await add_user(s, email="v@demo.io", password=PW, org_id="demo", role="viewer")
        ids = dict((await s.execute(select(DeviceRow.name, DeviceRow.id))).all())
        sites = dict((await s.execute(select(SiteRow.code, SiteRow.id))).all())
        now = datetime.now(UTC)
        for k in range(30):
            day = APR + timedelta(days=k)
            if day.day == 15:
                continue  # rollup missing
            for name, perf in (("GES01-INV11", 5000.0), ("GES01-INV12", 4000.0), ("GES01-INV13", 5000.0)):
                s.add(EnergyDailyRow(device_id=ids[name], day=day, org_id="demo", site_id=sites["GES01"],
                                     energy_wh=150_000.0, curtail_loss_wh=1000.0, curtailed_slots=4,
                                     production_slots=40, available_slots=39 if name.endswith("13") else 40,
                                     counter_breaks=0, perf_yield=perf, perf_ref=5000.0, computed_at=now))  # fmt: skip
        ev = [
            ("GES01", "GES01-INV12", L(APR, 11), L(APR, 11, 30), "critical", "string_open:1B", "string 1B akım yok"),
            ("GES01", "GES01-INV13", L(APR + timedelta(days=9), 9), None, "warning", "temp_high", "sıcaklık <yüksek>"),
            ("GES01", "GES01-INV11", L(APR - timedelta(days=3), 9), None, "warning", "iso_low", "önceden açık"),
            ("GES01", "GES01-INV11", L(APR - timedelta(days=3), 9), L(APR - timedelta(days=2), 9), "info", "x", "eski"),
            ("GES02", "GES02-INV11", L(APR, 12), None, "critical", "alarm:9", "başka saha"),
        ]
        for site, dev, ts, cleared, sev, code, msg in ev:
            s.add(EventRow(org_id="demo", ts=ts, site_id=sites[site], device_id=ids[dev], kind="alarm",
                           severity=sev, code=code, message=msg, cleared_at=cleared))  # fmt: skip
    await eng.dispose()
    return sites


async def test_build_and_render(db_url: str) -> None:
    sites = await _seed(db_url)
    eng = make_engine(db_url)
    async with session_factory(eng)() as s:
        rep = await build_site_report(s, "demo", sites["GES01"], APR, date(2026, 4, 30))
        day = await build_site_report(s, "demo", sites["GES01"], APR, APR)
        with pytest.raises(LookupError):
            await build_site_report(s, "other", sites["GES01"], APR, APR)
    await eng.dispose()
    assert (rep.kind, rep.period, day.kind, day.period) == ("monthly", "2026-04", "daily", "2026-04-01")
    assert rep.missing_days == [date(2026, 4, 15)] and len(rep.days) == 29
    assert rep.total.energy_kwh == pytest.approx(29 * 3 * 150) and rep.total.curtailed_h == 29 * 3
    assert rep.total.availability_pct == pytest.approx(100 * (29 * 119) / (29 * 120))
    weak = [(d.name, d.weak) for d in rep.devices]
    assert weak == [("GES01-INV11", False), ("GES01-INV12", True), ("GES01-INV13", False)]
    assert [a.code for a in rep.alarms] == ["iso_low", "string_open:1B", "temp_high"]  # open before + in period
    assert rep.alarm_counts == {"critical": 1, "warning": 2} and rep.alarms[1].duration_min == 30
    assert rep.alarms[0].ts.tzinfo is not None and rep.alarms[1].ts.hour == 11  # local time
    html = to_html(rep)
    assert "Aylık saha raporu — GES01 — 2026-04" in html and "13.050,0" in html  # tr number format
    assert "sıcaklık &lt;yüksek&gt;" in html and "15.04" in html  # escaped; missing day listed
    assert "Monthly site report" in to_html(rep, "en") and title(day) == "Günlük saha raporu — GES01 — 2026-04-01"
    assert num(1234.5, 1, "tr") == "1.234,5" and num(1234.5, 1, "en") == "1,234.5" and num(None, 1, "tr") == "–"
    pdf = to_pdf(rep)
    assert pdf.startswith(b"%PDF") and len(pdf) > 5000
    wb = load_workbook(io.BytesIO(to_xlsx(rep)))
    assert wb.sheetnames == ["Özet", "Günler", "İnverterler", "Alarmlar"]
    summary = {r[0]: r[1] for r in wb["Özet"].iter_rows(values_only=True)}
    assert summary["Enerji (kWh)"] == pytest.approx(13_050) and summary["Kronik düşük performans"] == "GES01-INV12"
    assert wb["Günler"].max_row == 30 and wb["Alarmlar"]["E3"].value == "string 1B akım yok"
    assert wb["İnverterler"]["F3"].value == pytest.approx(0.8)


async def test_report_api(db_url: str) -> None:
    sites = await _seed(db_url)
    app = create_app(Settings(database_url=db_url, jwt_secret="t" * 32))
    async with app.router.lifespan_context(app):
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        assert (await c.post("/auth/login", json={"email": "v@demo.io", "password": PW})).status_code == 200
        url = f"/reports/site/{sites['GES01']}"
        q = {"start": "2026-04-01", "end": "2026-04-30"}
        pdf = await c.get(url, params=q)
        xlsx = await c.get(url, params={**q, "format": "xlsx"})
        html = await c.get(url, params={**q, "format": "html", "lang": "en"})
        assert (await c.get("/reports/site/999", params=q)).status_code == 404
        assert (await c.get(url, params={"start": "2026-04-01", "end": "2026-06-30"})).status_code == 422
        await c.aclose()
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"] == 'attachment; filename="sunowl-GES01-2026-04.pdf"'
    assert pdf.content.startswith(b"%PDF")
    assert xlsx.headers["content-type"].startswith("application/vnd.openxml") and xlsx.content[:2] == b"PK"
    assert "Monthly site report" in html.text and html.headers["content-disposition"].startswith("inline")
