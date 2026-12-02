import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, text

from sunowl.core.fleet import sim_fleet
from sunowl.db.engine import make_engine, session_factory
from sunowl.db.migrate import downgrade, upgrade
from sunowl.db.rollup import has_timescale, rollup
from sunowl.db.schema import DeviceRow, GatewayRow, MeasurementRow, SiteRow
from sunowl.db.sync import sync_fleet

TABLES = {
    "orgs",
    "sites",
    "gateways",
    "devices",
    "users",
    "measurements",
    "device_status",
    "events",
    "commands",
    "audit_log",
}


async def _tables(url: str) -> set[str]:
    eng = make_engine(url)
    async with eng.connect() as c:
        rows = await c.execute(text("select tablename from pg_tables where schemaname = 'public'"))
        names = {r[0] for r in rows}
    await eng.dispose()
    return names


def test_migration_up_down_up(db_url: str) -> None:
    upgrade(db_url)
    assert asyncio.run(_tables(db_url)) >= TABLES
    downgrade(db_url)
    assert asyncio.run(_tables(db_url)) <= {"alembic_version"}
    upgrade(db_url)
    assert asyncio.run(_tables(db_url)) >= TABLES


async def test_sync_and_rollup(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    sf = session_factory(eng)
    try:
        fleet = sim_fleet(2, 3)
        async with sf() as s, s.begin():
            rep = await sync_fleet(s, fleet)
        assert len(rep.added) == 1 + 2 + 2 + 6 and not rep.updated
        async with sf() as s, s.begin():
            rep = await sync_fleet(s, fleet)
        assert not rep.added and not rep.updated and not rep.deactivated

        # change: drop site 2, rename a device, disable one
        s1 = fleet.sites[0]
        gw = s1.gateways[0]
        devs = (gw.devices[0].model_copy(update={"name": "renamed"}), gw.devices[1])
        fleet2 = fleet.model_copy(
            update={"sites": (s1.model_copy(update={"gateways": (gw.model_copy(update={"devices": devs}),)}),)}
        )
        async with sf() as s, s.begin():
            rep = await sync_fleet(s, fleet2)
        assert rep.updated == ["device GES01-GW1/11"]
        assert set(rep.deactivated) == {
            "site GES02",
            "gateway GES02-GW1",
            "device GES01-INV13",
            *(f"device GES02-INV{n}" for n in (11, 12, 13)),
        }
        async with sf() as s:
            assert await s.scalar(select(func.count()).select_from(DeviceRow).where(DeviceRow.enabled)) == 2
            assert await s.scalar(select(SiteRow.active).where(SiteRow.code == "GES02")) is False
            dev_ids = list(
                (await s.scalars(select(DeviceRow.id).join(GatewayRow).where(GatewayRow.code == "GES01-GW1"))).all()
            )

        # measurements: one device, 1 hour of 1-minute samples, 20 kW and +333 Wh/min
        t0 = datetime(2026, 6, 21, 9, 0, tzinfo=UTC)
        async with sf() as s, s.begin():
            for i in range(60):
                s.add(
                    MeasurementRow(
                        ts=t0 + timedelta(minutes=i),
                        device_id=dev_ids[0],
                        org_id="demo",
                        ac_power_w=20000.0 + i,
                        energy_total_wh=1e6 + 333 * i,
                        temp_inverter_c=40.0,
                    )
                )
        async with eng.connect() as c:
            ts = await has_timescale(c)
            rows5 = await rollup(
                c,
                org_id="demo",
                device_ids=dev_ids,
                start=t0,
                end=t0 + timedelta(hours=1),
                bucket="5m",
                use_timescale=False,
            )
            rows1h = await rollup(
                c,
                org_id="demo",
                device_ids=dev_ids,
                start=t0,
                end=t0 + timedelta(hours=1),
                bucket="1h",
                use_timescale=False,
            )
            other = await rollup(
                c,
                org_id="other",
                device_ids=dev_ids,
                start=t0,
                end=t0 + timedelta(hours=1),
                bucket="1h",
                use_timescale=False,
            )
        assert len(rows5) == 12 and all(r.samples == 5 for r in rows5)
        assert rows5[0].bucket == t0 and rows5[0].ac_power_w_avg == pytest.approx(20002)
        assert rows5[0].energy_wh == pytest.approx(333 * 4)
        assert len(rows1h) == 1 and rows1h[0].ac_power_w_max == 20059 and rows1h[0].temp_inverter_c_avg == 40
        assert other == []  # org isolation
        assert ts in (True, False)
    finally:
        await eng.dispose()


async def test_rollup_timescale_path(db_url: str) -> None:
    await asyncio.to_thread(upgrade, db_url)
    eng = make_engine(db_url)
    try:
        async with eng.connect() as c:
            if not await has_timescale(c):
                pytest.skip("TimescaleDB yok (D-018): continuous aggregate yolu atlandı")
            t0 = datetime(2026, 6, 21, tzinfo=UTC)
            rows = await rollup(c, org_id="demo", device_ids=[1], start=t0, end=t0 + timedelta(days=1), bucket="1h")
            assert rows == []
    finally:
        await eng.dispose()
